from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from backend.core.config import Settings
from backend.database import get_db
from backend.main import app


def test_home(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.json() == {"message": "Welcome to Expense Tracker API!"}


def test_home_redirects_browser_to_web_ui(client):
    r = client.get(
        "/",
        headers={"Accept": "text/html,application/xhtml+xml"},
        follow_redirects=False,
    )
    assert r.status_code == 302
    assert r.headers["location"] == "/app/login.html"


def test_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "connected"}


def test_health_db_failure_returns_503():
    class BrokenSession:
        def execute(self, _stmt):
            raise OperationalError("SELECT 1", {}, Exception("db down"))

    def override_broken_db():
        yield BrokenSession()

    app.dependency_overrides[get_db] = override_broken_db
    try:
        with TestClient(app) as c:
            r = c.get("/health")
        assert r.status_code == 503
        assert r.json()["detail"] == "Database connection failed"
    finally:
        app.dependency_overrides.clear()


def test_normalize_managed_postgres_urls():
    s1 = Settings(
        database_url="postgres://user:pass@host:5432/db",
        secret_key="x",
    )
    s2 = Settings(
        database_url="postgresql://user:pass@host:5432/db",
        secret_key="x",
    )
    assert s1.database_url == "postgresql+psycopg://user:pass@host:5432/db"
    assert s2.database_url == "postgresql+psycopg://user:pass@host:5432/db"
