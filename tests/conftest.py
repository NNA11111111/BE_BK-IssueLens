import os

import psycopg
import pytest

ADMIN_URL = os.environ.get(
    "TEST_ADMIN_URL", "postgresql://issuelens:issuelens@127.0.0.1:5432/postgres"
)
TEST_URL = ADMIN_URL.rsplit("/", 1)[0] + "/issuelens_test"
os.environ["DATABASE_URL"] = TEST_URL

from fastapi.testclient import TestClient

from app import photos
from app.main import app
from app.reset import reset


@pytest.fixture(scope="session", autouse=True)
def database():
    with psycopg.connect(ADMIN_URL, autocommit=True) as conn:
        conn.execute("DROP DATABASE IF EXISTS issuelens_test WITH (FORCE)")
        conn.execute("CREATE DATABASE issuelens_test")
    reset(TEST_URL)


@pytest.fixture(scope="session")
def client(database):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def empty_tickets(client, tmp_path, monkeypatch):
    monkeypatch.setattr(photos, "PHOTO_DIR", tmp_path)
    with psycopg.connect(TEST_URL) as conn:
        conn.execute("TRUNCATE tickets CASCADE")


@pytest.fixture
def db():
    with psycopg.connect(TEST_URL, autocommit=True) as conn:
        yield conn
