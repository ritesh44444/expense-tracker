from backend.core.config import settings
from backend.core.rate_limit import auth_rate_limiter


def test_auth_rate_limiter_blocks_burst_with_429(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(auth_rate_limiter, "max_requests", 3)
    monkeypatch.setattr(auth_rate_limiter, "window_seconds", 60)
    auth_rate_limiter.reset()

    headers = {"X-Forwarded-For": "203.0.113.99"}
    for _ in range(3):
        r = client.post(
            "/login",
            json={"email": "nobody@example.com", "password": "wrongpassword"},
            headers=headers,
        )
        assert r.status_code == 401

    blocked = client.post(
        "/login",
        json={"email": "nobody@example.com", "password": "wrongpassword"},
        headers=headers,
    )
    assert blocked.status_code == 429
    assert "retry-after" in blocked.headers

    # Different client IP should still be allowed.
    other_ip = client.post(
        "/login",
        json={"email": "nobody@example.com", "password": "wrongpassword"},
        headers={"X-Forwarded-For": "203.0.113.100"},
    )
    assert other_ip.status_code == 401
