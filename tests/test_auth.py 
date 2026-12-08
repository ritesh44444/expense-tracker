def test_register_and_login(client):
    email = "alice@example.com"
    r = client.post(
        "/register", json={"email": email, "password": "password123"}
    )
    assert r.status_code == 200

    r = client.post(
        "/login", json={"email": email, "password": "password123"}
    )
    assert r.status_code == 200
    body = r.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"


def test_duplicate_registration_rejected(client):
    payload = {"email": "bob@example.com", "password": "password123"}
    assert client.post("/register", json=payload).status_code == 200
    assert client.post("/register", json=payload).status_code == 400


def test_invalid_login_rejected(client):
    client.post(
        "/register",
        json={"email": "c@example.com", "password": "password123"},
    )
    r = client.post(
        "/login",
        json={"email": "c@example.com", "password": "wrongpass"},
    )
    assert r.status_code == 401


def test_short_password_rejected(client):
    r = client.post(
        "/register",
        json={"email": "d@example.com", "password": "short"},
    )
    assert r.status_code == 422


def test_malformed_email_rejected(client):
    r = client.post(
        "/register",
        json={"email": "not-an-email", "password": "password123"},
    )
    assert r.status_code == 422


def test_protected_route_requires_token(client):
    assert client.get("/expenses").status_code == 401


def test_garbage_token_rejected(client):
    r = client.get(
        "/expenses", headers={"Authorization": "Bearer not.a.jwt"}
    )
    assert r.status_code == 401