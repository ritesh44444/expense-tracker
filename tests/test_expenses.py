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
    assert len(r.json()) == 1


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


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/expenses/{eid}"),
        ("put", "/expenses/{eid}"),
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
    elif method == "delete":
        assert client.delete(resolved, headers=b_headers).status_code == 404

    # And the expense still exists for A — B's attempts changed nothing.
    assert client.get(f"/expenses/{eid}", headers=a_headers).status_code == 200