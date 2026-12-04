import os
os.environ["ARCADE_NO_DOTENV"] = "1"  # never inherit the developer .env (database, Redis, mail, model)
import tempfile

os.environ["ARCADE_DATA_DIR"] = tempfile.mkdtemp(prefix="arcade_quiz_tests_")
os.environ["INTERNAL_SECRET"] = "test-internal-secret-0123456789abcdef"
os.environ["LLM_PROVIDER"] = "fake"
os.environ["LLM_MODEL"] = "fake"
for name in ("GATEWAY_URL", "FAKE_LEAKY", "CALL_LOG_PATH", "GAMES_DATABASE_URL"):
    os.environ.pop(name, None)

import pytest
from fastapi.testclient import TestClient

import engine
import fake_model
import main
import recorder

SECRET = os.environ["INTERNAL_SECRET"]


def headers(player="TQ-QUIZ2222"):
    return {"x-internal-secret": SECRET, "x-player-id": player}


@pytest.fixture
def reported(monkeypatch):
    sent = []
    monkeypatch.setattr(engine, "report_result", lambda *args: sent.append(args) or True)
    return sent


@pytest.fixture
def client(tmp_path, reported):
    main.reset_store(tmp_path / "quiz.db")
    fake_model.clear_prompts()
    fake_model.clear_failures()
    recorder.clear_calls()
    with TestClient(main.app, raise_server_exceptions=False) as test_client:
        yield test_client
    fake_model.clear_failures()


@pytest.fixture
def game(client):
    reply = client.post("/games", json={"topic": "Science"}, headers=headers())
    assert reply.status_code == 201
    return reply.json()["id"]
