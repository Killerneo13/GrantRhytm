"""Test setup: a separate database qadam_test, deployed from the same SQL files.

The URLs are switched to qadam_test BEFORE the app is imported, because the
SQLAlchemy engine is created at import time.
"""
from __future__ import annotations

import os
import uuid
from urllib.parse import urlparse, urlunparse

import pytest

from app.core.config import get_settings

TEST_DB = os.environ.get("TEST_DATABASE_NAME", "qadam_test")


def _with_db(url: str, db_name: str) -> str:
    return urlunparse(urlparse(url)._replace(path=f"/{db_name}"))


_base = get_settings()
os.environ["DATABASE_URL"] = _with_db(_base.database_url, TEST_DB)
os.environ["ADMIN_DATABASE_URL"] = _with_db(_base.admin_database_url, TEST_DB)
os.environ["LEADERBOARD_TTL_SEC"] = "0"
get_settings.cache_clear()

from fastapi.testclient import TestClient  # noqa: E402

from scripts.init_db import create_database_if_missing, run_sql_files  # noqa: E402
from scripts.sqlfiles import to_psycopg_url  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def test_database() -> None:
    url = to_psycopg_url(get_settings().admin_database_url)
    create_database_if_missing(url)
    run_sql_files(url, include_demo=True, verbose=False)


@pytest.fixture(scope="session")
def app(test_database):  # noqa: ARG001
    from app.main import app as fastapi_app
    return fastapi_app


@pytest.fixture()
def client(app) -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    from app.services.auth import login_limiter
    login_limiter.reset()
    yield
    login_limiter.reset()


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def login(client: TestClient, email: str, password: str) -> dict[str, str]:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return auth_header(response.json()["access_token"])


@pytest.fixture()
def student_headers(client) -> dict[str, str]:
    return login(client, "student@example.com", "Student123!")


@pytest.fixture()
def admin_headers(client) -> dict[str, str]:
    return login(client, "admin@example.com", "Admin123!")


@pytest.fixture()
def new_user(client) -> dict:
    """A fresh student, so tests that change data do not affect each other."""
    email = f"test-{uuid.uuid4().hex[:10]}@example.com"
    response = client.post("/api/v1/auth/register", json={
        "email": email, "password": "Passw0rd!", "full_name": "Test Student",
        "target_score": 1400, "current_score": 1100,
    })
    assert response.status_code == 201, response.text
    body = response.json()
    return {"email": email, "password": "Passw0rd!", "id": body["user"]["id"],
            "headers": auth_header(body["access_token"])}
