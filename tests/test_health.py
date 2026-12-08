from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from backend.database import get_db
from backend.main import app


def test_home(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.json() == {"message": "Welcome to Expense Tracker API!"}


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
