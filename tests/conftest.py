import os

import psycopg
import pytest

ADMIN_URL = os.environ.get(
    "TEST_ADMIN_URL", "postgresql://issuelens:issuelens@127.0.0.1:5432/postgres"
)
TEST_DB = f"issuelens_test_{os.getpid()}"
TEST_URL = ADMIN_URL.rsplit("/", 1)[0] + f"/{TEST_DB}"
os.environ["DATABASE_URL"] = TEST_URL
os.environ.pop("ANTHROPIC_API_KEY", None)

from fastapi.testclient import TestClient

from app import photos
from app.accounts import add
from app.main import app
from app.reset import reset


PASSWORD = "test-only-password"
ACCOUNTS = {"staff": None, "electric": "Điện", "electric2": "Điện", "cooling": "Điện lạnh"}


@pytest.fixture(scope="session", autouse=True)
def database():
    with psycopg.connect(ADMIN_URL, autocommit=True) as conn:
        conn.execute(f"CREATE DATABASE {TEST_DB}")
    reset(TEST_URL)
    with psycopg.connect(TEST_URL) as conn:
        for name, team in ACCOUNTS.items():
            add(conn, f"{name}@test.vn", PASSWORD, name, team)
    yield
    with psycopg.connect(ADMIN_URL, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE {TEST_DB} WITH (FORCE)")


@pytest.fixture(scope="session")
def client(database):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def empty_tickets(client, tmp_path, monkeypatch):
    monkeypatch.setattr(photos, "PHOTO_DIR", tmp_path)
    with psycopg.connect(TEST_URL) as conn:
        conn.execute("TRUNCATE tickets, login_failures CASCADE")


@pytest.fixture(scope="session")
def login(client):
    signed_in = {}

    def headers(name):
        if name not in signed_in:
            reply = client.post(
                "/auth/login", json={"email": f"{name}@test.vn", "password": PASSWORD}
            )
            client.cookies.clear()
            signed_in[name] = {"Authorization": f"Bearer {reply.json()['token']}"}
        return signed_in[name]

    return headers


@pytest.fixture
def db():
    with psycopg.connect(TEST_URL, autocommit=True) as conn:
        yield conn
