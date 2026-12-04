import os
os.environ["ARCADE_NO_DOTENV"] = "1"  # never inherit the developer .env (database, Redis, mail, model)
import tempfile

os.environ["ARCADE_DATA_DIR"] = tempfile.mkdtemp(prefix="arcade_kitchen_tests_")
os.environ["INTERNAL_SECRET"] = "test-internal-secret-0123456789abcdef"
os.environ["LLM_PROVIDER"] = "fake"
os.environ["LLM_MODEL"] = "fake"
for name in ("GATEWAY_URL", "FAKE_LEAKY", "CALL_LOG_PATH", "GAMES_DATABASE_URL"):
    os.environ.pop(name, None)

import pytest
from fastapi.testclient import TestClient

import fake_model
import jobs as jobs_module
import main
import recorder

SECRET = os.environ["INTERNAL_SECRET"]


def headers(player="TQ-COOK2222"):
    return {"x-internal-secret": SECRET, "x-player-id": player}


@pytest.fixture
def reported(monkeypatch):
    sent = []
    monkeypatch.setattr(jobs_module, "report_result", lambda *args: sent.append(args) or True)
    return sent


@pytest.fixture
def client(tmp_path, reported):
    main.reset_jobs(tmp_path / "kitchen.db", inline=True)
    fake_model.clear_prompts()
    fake_model.clear_failures()
    recorder.clear_calls()
    with TestClient(main.app, raise_server_exceptions=False) as test_client:
        yield test_client
    fake_model.clear_failures()


def order(client, ingredients, allergies=(), servings=2, player="TQ-COOK2222"):
    reply = client.post("/orders", json={"ingredients": list(ingredients), "allergies": list(allergies),
                                         "servings": servings}, headers=headers(player))
    return reply


def finished(client, ingredients, allergies=(), player="TQ-COOK2222"):
    reply = order(client, ingredients, allergies, player=player)
    assert reply.status_code == 202, reply.text
    return client.get(f"/orders/{reply.json()['id']}", headers=headers(player)).json()
