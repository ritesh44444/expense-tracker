import os
import uuid

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.core.config import settings
from backend.core.rate_limit import auth_rate_limiter
from backend.database import get_db
from backend.main import app
from backend.models import Base

load_dotenv()

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

# Refuse to run against a real DB if the test URL is missing —
# this is the guard that stops you from wiping dev data.
if not TEST_DATABASE_URL:
    raise RuntimeError(
        "Set TEST_DATABASE_URL before running tests, e.g. "
        "postgresql+psycopg://user:pass@localhost:5432/expense_tracker_test"
    )

engine = create_engine(TEST_DATABASE_URL)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False)


@pytest.fixture(scope="session", autouse=True)
def setup_database():
    # Fresh schema every test run. Safe because this engine points
    # at TEST_DATABASE_URL, not your dev database.
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    original = settings.rate_limit_enabled
    settings.rate_limit_enabled = False
    auth_rate_limiter.reset()
    yield
    auth_rate_limiter.reset()
    settings.rate_limit_enabled = original


@pytest.fixture()
def db_session():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client(db_session):
    # Override the app's get_db so every route uses the test session.
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def user_token(client):
    """Register + login a fresh user; return the bearer token."""
    email = f"user_{uuid.uuid4().hex[:8]}@example.com"
    password = "testpassword123"

    r = client.post("/register", json={"email": email, "password": password})
    assert r.status_code == 200, r.text

    r = client.post("/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture()
def auth_headers(user_token):
    return {"Authorization": f"Bearer {user_token}"}
