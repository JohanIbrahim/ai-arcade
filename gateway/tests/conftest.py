import os
import tempfile
from pathlib import Path

_folder = Path(tempfile.mkdtemp(prefix="arcade_gateway_tests_"))
os.environ["DATABASE_URL"] = "sqlite:///" + (_folder / "gateway.db").as_posix()
os.environ["INTERNAL_SECRET"] = "test-internal-secret-0123456789abcdef"
os.environ["JWT_SECRET"] = "test-jwt-secret-0123456789abcdef0123456789"
os.environ["SITE_URL"] = "http://localhost:3100"
os.environ["LLM_PROVIDER"] = "fake"

import pytest
from fastapi.testclient import TestClient

import accounts
import db as database
import main

PASSWORD = "Correct-Horse-Battery-42"
OTHER_PASSWORD = "Another-Strong-Pass-77"


@pytest.fixture(autouse=True)
def fresh_database():
    database.Base.metadata.drop_all(database.engine)
    database.Base.metadata.create_all(database.engine)
    yield


@pytest.fixture
def db():
    session = database.SessionLocal()
    yield session
    session.close()


@pytest.fixture
def client():
    with TestClient(main.app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def sent_mail(monkeypatch):
    sent = []
    monkeypatch.setattr(main.mailer, "send_reset_link", lambda to, link: sent.append((to, link)) or True)
    return sent


@pytest.fixture
def user(db):
    return accounts.register(db, "ada@example.com", "ada_l", PASSWORD, PASSWORD)


def token_from(link):
    assert "#token=" in link and "?" not in link
    return link.split("#token=", 1)[1]
