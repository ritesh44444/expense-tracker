from datetime import date

import pytest


def _expense(**overrides):
    payload = {
        "title": "Lunch",
        "amount": "250.00",
        "category": "Food",
        "date": "2026-01-15",
        "description": "Team lunch",
    }
    payload.update(overrides)
    return payload


def test_create_and_list_expense(client, auth_headers):
    r = client.post("/expenses", json=_expense(), headers=auth_headers)
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["title"] == "Lunch"
    assert float(created["amount"]) == 250.0

    r = client.get("/expenses", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert len(body["items"]) == 1


def test_negative_amount_rejected(client, auth_headers):
    r = client.post(
        "/expenses", json=_expense(amount="-5"), headers=auth_headers
    )
    assert r.status_code == 422


def test_zero_amount_rejected(client, auth_headers):
    r = client.post(
        "/expenses", json=_expense(amount="0"), headers=auth_headers
    )
    assert r.status_code == 422


def test_update_expense(client, auth_headers):
    r = client.post("/expenses", json=_expense(), headers=auth_headers)
    eid = r.json()["id"]

    r = client.put(
        f"/expenses/{eid}",
        json=_expense(title="Dinner", amount="300"),
        headers=auth_headers,
    )
    assert r.status_code == 200
    assert r.json()["title"] == "Dinner"


def test_patch_expense_partial_and_clear_description(client, auth_headers):
    r = client.post("/expenses", json=_expense(), headers=auth_headers)
    eid = r.json()["id"]

    r = client.patch(
        f"/expenses/{eid}",
        json={"amount": "199.50", "description": None},
        headers=auth_headers,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "Lunch"
    assert float(body["amount"]) == 199.50
    assert body["description"] is None


def test_patch_expense_rejects_null_required_field(client, auth_headers):
    r = client.post("/expenses", json=_expense(), headers=auth_headers)
    eid = r.json()["id"]

    r = client.patch(
        f"/expenses/{eid}",
        json={"title": None},
        headers=auth_headers,
    )
    assert r.status_code == 422


def test_delete_expense(client, auth_headers):
    r = client.post("/expenses", json=_expense(), headers=auth_headers)
    eid = r.json()["id"]

    assert (
        client.delete(f"/expenses/{eid}", headers=auth_headers).status_code
        == 200
    )
    assert (
        client.get(f"/expenses/{eid}", headers=auth_headers).status_code
        == 404
    )


def test_filter_search_sort_and_pagination(client, auth_headers):
    samples = [
        _expense(
            title="Coffee",
            amount="120.00",
            category="Food",
            date="2026-01-10",
            description="Morning espresso",
        ),
        _expense(
            title="Metro Pass",
            amount="500.00",
            category="Transport",
            date="2026-01-12",
            description="Monthly commute",
        ),
        _expense(
            title="Dinner",
            amount="800.00",
            category="Food",
            date="2026-01-20",
            description="Client meal",
        ),
    ]
    for item in samples:
        assert client.post("/expenses", json=item, headers=auth_headers).status_code == 201

    # Filter by category
    r = client.get("/expenses?category=Food", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["total"] == 2

    # Filter by date range
    r = client.get(
        "/expenses?start_date=2026-01-11&end_date=2026-01-15",
        headers=auth_headers,
    )
    assert r.status_code == 200
    assert [i["title"] for i in r.json()["items"]] == ["Metro Pass"]

    # Search matches description too
    r = client.get("/expenses?search=espresso", headers=auth_headers)
    assert r.status_code == 200
    assert [i["title"] for i in r.json()["items"]] == ["Coffee"]

    # Sort + pagination
    r = client.get(
        "/expenses?sort_by=amount&order=desc&limit=2&offset=1",
        headers=auth_headers,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 3
    assert [i["title"] for i in body["items"]] == ["Metro Pass", "Coffee"]


def test_invalid_date_range_rejected(client, auth_headers):
    r = client.get(
        "/expenses?start_date=2026-02-10&end_date=2026-02-01",
        headers=auth_headers,
    )
    assert r.status_code == 400


def test_expense_summary_sql_aggregation(client, auth_headers):
    # Empty state returns zeros cleanly
    empty_res = client.get("/expenses/summary", headers=auth_headers)
    assert empty_res.status_code == 200
    assert float(empty_res.json()["total_spending"]) == 0.0
    assert empty_res.json()["expense_count"] == 0

    this_month = date.today().isoformat()
    samples = [
        _expense(title="Groceries", amount="400.50", category="Food", date=this_month),
        _expense(title="Taxi", amount="150.00", category="Transport", date=this_month),
        _expense(title="Old Flight", amount="2000.00", category="Transport", date="2025-01-01"),
    ]
    for item in samples:
        assert client.post("/expenses", json=item, headers=auth_headers).status_code == 201

    r = client.get("/expenses/summary", headers=auth_headers)
    assert r.status_code == 200
    summary = r.json()
    assert float(summary["total_spending"]) == 2550.50
    assert float(summary["monthly_spending"]) == 550.50
    assert summary["expense_count"] == 3
    assert summary["by_category"][0]["category"] == "Transport"
    assert float(summary["by_category"][0]["total"]) == 2150.00
    assert summary["by_category"][0]["count"] == 2
    assert summary["by_category"][1]["category"] == "Food"


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/expenses/{eid}"),
        ("put", "/expenses/{eid}"),
        ("patch", "/expenses/{eid}"),
        ("delete", "/expenses/{eid}"),
    ],
)
def test_user_cannot_access_other_users_expense(client, method, path):
    """The headline test: user B must not read, update, or delete user A's data."""
    a_email, a_pw = "a@example.com", "password123"
    b_email, b_pw = "b@example.com", "password123"

    client.post("/register", json={"email": a_email, "password": a_pw})
    client.post("/register", json={"email": b_email, "password": b_pw})

    a_token = client.post(
        "/login", json={"email": a_email, "password": a_pw}
    ).json()["access_token"]
    b_token = client.post(
        "/login", json={"email": b_email, "password": b_pw}
    ).json()["access_token"]

    a_headers = {"Authorization": f"Bearer {a_token}"}
    b_headers = {"Authorization": f"Bearer {b_token}"}

    eid = client.post(
        "/expenses", json=_expense(), headers=a_headers
    ).json()["id"]

    resolved = path.format(eid=eid)

    if method == "get":
        assert client.get(resolved, headers=b_headers).status_code == 404
    elif method == "put":
        assert (
            client.put(resolved, json=_expense(), headers=b_headers).status_code
            == 404
        )
    elif method == "patch":
        assert (
            client.patch(
                resolved, json={"title": "Hacked"}, headers=b_headers
            ).status_code
            == 404
        )
    elif method == "delete":
        assert client.delete(resolved, headers=b_headers).status_code == 404

    # And the expense still exists for A — B's attempts changed nothing.
    assert client.get(f"/expenses/{eid}", headers=a_headers).status_code == 200
