from datetime import datetime, timedelta, timezone

from backend.core.security import hash_refresh_token
from backend.models import RefreshToken


def test_refresh_token_rotation_and_reuse_detection(client):
    email = "rot@example.com"
    pw = "password123"
    assert client.post("/register", json={"email": email, "password": pw}).status_code == 200

    login_res = client.post("/login", json={"email": email, "password": pw})
    assert login_res.status_code == 200
    rt1 = login_res.json()["refresh_token"]

    # Rotate rt1 -> rt2
    ref_res = client.post("/refresh", json={"refresh_token": rt1})
    assert ref_res.status_code == 200
    rt2 = ref_res.json()["refresh_token"]
    assert rt2 != rt1

    # Reusing already-rotated rt1 triggers reuse detection and revokes rt2 too.
    reuse_res = client.post("/refresh", json={"refresh_token": rt1})
    assert reuse_res.status_code == 401

    revoked_chain = client.post("/refresh", json={"refresh_token": rt2})
    assert revoked_chain.status_code == 401


def test_logout_revokes_refresh_token(client):
    email = "out@example.com"
    pw = "password123"
    client.post("/register", json={"email": email, "password": pw})
    rt = client.post("/login", json={"email": email, "password": pw}).json()[
        "refresh_token"
    ]

    assert client.post("/logout", json={"refresh_token": rt}).status_code == 200
    assert client.post("/refresh", json={"refresh_token": rt}).status_code == 401


def test_expired_refresh_token_rejected(client, db_session):
    email = "exp@example.com"
    pw = "password123"
    client.post("/register", json={"email": email, "password": pw})
    rt = client.post("/login", json={"email": email, "password": pw}).json()[
        "refresh_token"
    ]

    row = (
        db_session.query(RefreshToken)
        .filter(RefreshToken.token_hash == hash_refresh_token(rt))
        .first()
    )
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()

    assert client.post("/refresh", json={"refresh_token": rt}).status_code == 401


def test_demo_login_seeds_data_and_issues_tokens(client):
    res = client.post("/demo-login")
    assert res.status_code == 200
    tokens = res.json()
    assert "access_token" in tokens
    assert "refresh_token" in tokens

    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    expenses = client.get("/expenses", headers=headers).json()
    budgets = client.get("/budgets", headers=headers).json()
    recurring = client.get("/recurring", headers=headers).json()

    assert expenses["total"] >= 5
    assert len(budgets["items"]) >= 3
    assert len(recurring) >= 1
