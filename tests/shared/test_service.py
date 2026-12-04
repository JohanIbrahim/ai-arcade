import time

import pytest
from fastapi import Depends, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

import fake_model
import recorder
from arcade import from_gateway
from conftest import TEST_SECRET
from service import make_app

PASSWORD = "Sup3r-Secret-Passw0rd!"


class Login(BaseModel):
    email: str
    password: str
    age: int


@pytest.fixture
def client():
    purged = []
    app = make_app("quiz", purge=lambda player_id: purged.append(player_id) or 1)

    @app.get("/games")
    def games(player=Depends(from_gateway)):
        recorder.record("quiz", "host", time.time(), 1, 1, "fake")
        return {"player": player}

    @app.post("/echo")
    def echo(body: Login):
        return {"ok": True}

    @app.get("/boom")
    def boom():
        raise ValueError("internal detail /secret/path line 42")

    @app.get("/teapot")
    def teapot():
        raise HTTPException(429, "Slow down.", headers={"Retry-After": "12"})

    test_client = TestClient(app, raise_server_exceptions=False)
    test_client.purged = purged
    return test_client


GOOD = {"x-internal-secret": TEST_SECRET, "x-player-id": "TQ-ABCDEFGH"}


def test_health_needs_no_secret_and_hides_key(client, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-should-never-show")
    reply = client.get("/health")
    assert reply.status_code == 200
    assert reply.json() == {"status": "ok", "game": "quiz", "provider": "fake", "model": "fake"}
    assert "sk-should-never-show" not in reply.text


def test_from_gateway_accepts_right_secret(client):
    reply = client.get("/games", headers=GOOD)
    assert reply.status_code == 200 and reply.json() == {"player": "TQ-ABCDEFGH"}


@pytest.mark.parametrize("headers", [
    {},
    {"x-player-id": "TQ-ABCDEFGH"},
    {"x-internal-secret": "wrong", "x-player-id": "TQ-ABCDEFGH"},
    {"x-internal-secret": TEST_SECRET},
    {"x-internal-secret": "sécret-ünïcode", "x-player-id": "TQ-ABCDEFGH"},
])
def test_from_gateway_rejects_bad_calls_with_403(client, headers):
    encoded = {k: v.encode("utf-8") for k, v in headers.items()}
    reply = client.get("/games", headers=encoded)
    assert reply.status_code == 403
    assert reply.json() == {"message": "Only the gateway may call this.", "code": "forbidden"}


def test_internal_calls_needs_secret(client):
    client.get("/games", headers=GOOD)
    assert client.get("/internal/calls").status_code == 403
    assert client.get("/internal/calls", headers={"x-internal-secret": "nope"}).status_code == 403
    reply = client.get("/internal/calls", headers={"x-internal-secret": TEST_SECRET})
    assert reply.status_code == 200 and len(reply.json()["calls"]) == 1
    assert client.delete("/internal/calls").status_code == 403
    assert client.delete("/internal/calls", headers={"x-internal-secret": TEST_SECRET}).status_code == 200
    assert recorder.get_calls() == []


def test_internal_prompts_only_for_fake(client, monkeypatch):
    fake_model.fake_reply("quiz", "host", "a prompt")
    fake_model.fake_reply("mystery", "suspect", "other game")
    headers = {"x-internal-secret": TEST_SECRET}
    assert client.get("/internal/prompts").status_code == 403
    prompts = client.get("/internal/prompts", headers=headers).json()["prompts"]
    assert prompts == [{"game": "quiz", "step": "host", "prompt": "a prompt"}]
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    assert client.get("/internal/prompts", headers=headers).status_code == 404


def test_delete_player_calls_purge(client):
    assert client.delete("/internal/players/TQ-X").status_code == 403
    reply = client.delete("/internal/players/TQ-X", headers={"x-internal-secret": TEST_SECRET})
    assert reply.status_code == 200 and client.purged == ["TQ-X"]


def test_request_id_created_and_echoed(client):
    created = client.get("/health").headers["x-request-id"]
    assert created.startswith("req_") and len(created) == 16
    assert client.get("/health", headers={"x-request-id": "req_given"}).headers["x-request-id"] == "req_given"


def test_request_context_reaches_recorder(client):
    client.get("/games", headers={**GOOD, "x-request-id": "req_abc", "x-run-number": "4"})
    call = recorder.get_calls()[0]
    assert (call["request_id"], call["run"], call["player_id"]) == ("req_abc", "4", "TQ-ABCDEFGH")


def test_404_has_error_shape(client):
    reply = client.get("/nowhere")
    assert reply.status_code == 404
    assert set(reply.json()) == {"message", "code"} and reply.json()["code"] == "not_found"


def test_429_keeps_retry_after(client):
    reply = client.get("/teapot")
    assert reply.status_code == 429
    assert reply.headers["retry-after"] == "12"
    assert reply.json() == {"message": "Slow down.", "code": "too_many_requests", "retry_after": 12}


def test_unexpected_error_has_no_stack_trace(client):
    reply = client.get("/boom")
    assert reply.status_code == 500
    assert reply.json()["code"] == "server_error"
    assert "secret/path" not in reply.text and "Traceback" not in reply.text and "ValueError" not in reply.text


def test_validation_error_never_echoes_password(client):
    reply = client.post("/echo", json={"email": "a@b.co", "password": PASSWORD, "age": "not-a-number"})
    assert reply.status_code == 422
    assert PASSWORD not in reply.text and "not-a-number" not in reply.text
    body = reply.json()
    assert body["code"] == "invalid_input" and "age" in body["message"]
    assert set(body) == {"message", "code"}
