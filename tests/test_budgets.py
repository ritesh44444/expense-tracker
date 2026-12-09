def _expense(title="Lunch", amount="100.00", category="Food", exp_date="2026-04-10"):
    return {
        "title": title,
        "amount": amount,
        "category": category,
        "date": exp_date,
    }


def test_upsert_and_get_budget_statuses(client, auth_headers):
    # Create two budgets for 2026-04 and update one via PUT upsert
    r = client.put(
        "/budgets",
        json={"category": "Food", "month": "2026-04", "limit_amount": "500.00"},
        headers=auth_headers,
    )
    assert r.status_code == 200

    r = client.put(
        "/budgets",
        json={"category": "Food", "month": "2026-04", "limit_amount": "1000.00"},
        headers=auth_headers,
    )
    assert r.status_code == 200
    assert float(r.json()["limit_amount"]) == 1000.00

    client.put(
        "/budgets",
        json={"category": "Transport", "month": "2026-04", "limit_amount": "200.00"},
        headers=auth_headers,
    )
    client.put(
        "/budgets",
        json={"category": "Travel", "month": "2026-04", "limit_amount": "300.00"},
        headers=auth_headers,
    )

    # Spend: Food = 850 (warning 85%), Transport = 250 (over_budget 125%), Travel = 0 (ok)
    # Plus an expense in 2026-05 that must not count toward 2026-04.
    for payload in [
        _expense("Groceries", "850.00", "Food", "2026-04-05"),
        _expense("Cab", "250.00", "Transport", "2026-04-12"),
        _expense("May Dinner", "999.00", "Food", "2026-05-01"),
    ]:
        assert client.post("/expenses", json=payload, headers=auth_headers).status_code == 201

    res = client.get("/budgets?month=2026-04", headers=auth_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["month"] == "2026-04"

    by_cat = {item["category"]: item for item in body["items"]}
    assert by_cat["Food"]["status"] == "warning"
    assert float(by_cat["Food"]["spent_amount"]) == 850.0
    assert float(by_cat["Food"]["remaining_amount"]) == 150.0
    assert by_cat["Food"]["percent_used"] == 85.0

    assert by_cat["Transport"]["status"] == "over_budget"
    assert float(by_cat["Transport"]["remaining_amount"]) == -50.0

    assert by_cat["Travel"]["status"] == "ok"
    assert float(by_cat["Travel"]["spent_amount"]) == 0.0


def test_invalid_month_format_rejected(client, auth_headers):
    assert (
        client.put(
            "/budgets",
            json={"category": "Food", "month": "2026-13", "limit_amount": "500"},
            headers=auth_headers,
        ).status_code
        == 422
    )
    assert (
        client.get("/budgets?month=2026-1", headers=auth_headers).status_code
        == 422
    )


def test_budget_cross_user_isolation_and_delete(client):
    client.post("/register", json={"email": "ba@example.com", "password": "password123"})
    client.post("/register", json={"email": "bb@example.com", "password": "password123"})

    a_tok = client.post(
        "/login", json={"email": "ba@example.com", "password": "password123"}
    ).json()["access_token"]
    b_tok = client.post(
        "/login", json={"email": "bb@example.com", "password": "password123"}
    ).json()["access_token"]

    a_hdr = {"Authorization": f"Bearer {a_tok}"}
    b_hdr = {"Authorization": f"Bearer {b_tok}"}

    bid = client.put(
        "/budgets",
        json={"category": "Food", "month": "2026-04", "limit_amount": "500.00"},
        headers=a_hdr,
    ).json()["id"]

    # User B cannot see or delete User A's budget
    assert client.get("/budgets?month=2026-04", headers=b_hdr).json()["items"] == []
    assert client.delete(f"/budgets/{bid}", headers=b_hdr).status_code == 404

    # User A can delete their own budget
    assert client.delete(f"/budgets/{bid}", headers=a_hdr).status_code == 200
    assert client.get("/budgets?month=2026-04", headers=a_hdr).json()["items"] == []
