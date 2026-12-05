import json
import logging
import sys
import time
from pathlib import Path

import httpx
import pytest

import logs
import recorder
import tracing

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from helpers.services import Service, services_available  # noqa: E402


@pytest.fixture
def log_dir(tmp_path, monkeypatch):
    folder = tmp_path / "logs"
    monkeypatch.setenv("LOG_DIR", str(folder))
    monkeypatch.setenv("SERVICE_NAME", "unit")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    logs.reset()
    yield folder
    logs.reset()


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


# ---- clean_fields ----------------------------------------------------------------

def test_request_id_format():
    first, second = logs.new_request_id(), logs.new_request_id()
    assert first.startswith("req_") and len(first) == 16 and first != second


@pytest.mark.parametrize("key", ["password", "PASSWORD", "Password_Again", "current_password", "new_password",
                                 "token", "refresh_token", "Access_Token", "api_key", "LLM_API_KEY", "secret",
                                 "x-internal-secret", "jwt_secret", "Authorization", "cookie", "Set-Cookie",
                                 "canary", "answer_key", "password_hash", "secret_answer"])
def test_clean_fields_redacts_secret_keys(key):
    assert logs.clean_fields({key: "hunter2"}) == {key: "[REDACTED]"}


def test_clean_fields_keeps_token_counts_and_nested_values():
    cleaned = logs.clean_fields({"input_tokens": 412, "output_tokens": 96, "tokens_used": 5,
                                 "user": {"password": "x", "name": "ada"}, "items": [{"api_key": "k"}, "ok"]})
    assert cleaned == {"input_tokens": 412, "output_tokens": 96, "tokens_used": 5,
                       "user": {"password": "[REDACTED]", "name": "ada"}, "items": [{"api_key": "[REDACTED]"}, "ok"]}


def test_clean_fields_cuts_long_values_and_newlines():
    cleaned = logs.clean_fields({"prompt": "line one\nline two\r\n" + "x" * 1000})
    assert "\n" not in cleaned["prompt"] and "\r" not in cleaned["prompt"]
    assert len(cleaned["prompt"]) <= logs.MAX_FIELD_LENGTH + len("...[cut]")


def test_clean_fields_hides_configured_secret_values(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-fake-abcdefghijklmnop")
    monkeypatch.setenv("INTERNAL_SECRET", "internal-0123456789abcdef")
    cleaned = logs.clean_fields({"note": "key sk-fake-abcdefghijklmnop and internal-0123456789abcdef"})
    assert cleaned["note"] == "key [REDACTED] and [REDACTED]"


# ---- log_event -------------------------------------------------------------------

def test_log_event_writes_one_json_line_to_stdout_and_file(log_dir, capsys):
    line = logs.log_event("INFO", "contestant_answer", "req_abc123def456", player_id="TQ-AB12CD34", game="quiz",
                          game_id="3f9c", step="rookie", password="Correct-Horse-Battery-42",
                          prompt="You are Rookie.\nSecret stuff " + "y" * 900)
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1 and json.loads(out[0]) == line
    written = lines(log_dir / "unit.jsonl")
    assert written == [line]
    for key in ("time", "service", "level", "event", "request_id", "player_id", "game", "step"):
        assert key in line
    assert line["time"].endswith("Z") and line["service"] == "unit" and line["level"] == "INFO"
    assert line["password"] == "[REDACTED]" and len(line["prompt"]) < 400
    assert "Correct-Horse" not in (log_dir / "unit.jsonl").read_text(encoding="utf-8")


def test_log_event_uses_context_request_id_and_player(log_dir):
    tokens = recorder.current_request_id.set("req_fromcontext1"), recorder.current_player.set("TQ-CTX00001")
    try:
        line = logs.log_event("WARNING", "rate_limited", code="rate_limited")
    finally:
        recorder.current_request_id.reset(tokens[0])
        recorder.current_player.reset(tokens[1])
    assert line["request_id"] == "req_fromcontext1" and line["player_id"] == "TQ-CTX00001"


def test_log_level_threshold(log_dir, monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    assert logs.log_event("INFO", "quiet") is None
    assert logs.log_event("ERROR", "loud")["level"] == "ERROR"
    assert [line["event"] for line in lines(log_dir / "unit.jsonl")] == ["loud"]


def test_log_files_rotate_daily_and_keep_seven(log_dir):
    logs.log_event("INFO", "day_one")
    handler = next(h for h in logs._logger().handlers if isinstance(h, logging.handlers.TimedRotatingFileHandler))
    assert handler.when == "MIDNIGHT" and handler.backupCount == 7 and handler.utc
    handler.doRollover()
    logs.log_event("INFO", "day_two")
    files = sorted(path.name for path in log_dir.iterdir())
    assert len(files) == 2 and "unit.jsonl" in files
    assert [line["event"] for line in lines(log_dir / "unit.jsonl")] == ["day_two"]


def test_no_file_without_log_dir(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("LOG_DIR", raising=False)
    logs.reset()
    assert logs.log_event("INFO", "stdout_only")["event"] == "stdout_only"
    assert "stdout_only" in capsys.readouterr().out
    logs.reset()


# ---- timed_model_call --------------------------------------------------------------

def test_timed_model_call_records_and_logs_the_same_numbers(log_dir, monkeypatch):
    monkeypatch.setenv("PRICE_INPUT_PER_M", "0.5")
    monkeypatch.setenv("PRICE_OUTPUT_PER_M", "1.5")
    result = logs.timed_model_call("quiz", "rookie", "req_model000001",
                                   lambda: ("reply", {"input_tokens": 412, "output_tokens": 96}), model="m1")
    assert result[0] == "reply"
    call = recorder.get_calls()[-1]
    line = [entry for entry in lines(log_dir / "unit.jsonl") if entry["event"] == "model_call"][-1]
    assert call["input_tokens"] == line["input_tokens"] == 412 and call["output_tokens"] == line["output_tokens"] == 96
    assert line["request_id"] == call["request_id"] == "req_model000001"
    assert line["cost_usd"] == pytest.approx(412 * 0.5 / 1e6 + 96 * 1.5 / 1e6)
    assert line["outcome"] == "ok" and line["model"] == "m1" and isinstance(line["latency_ms"], int)
    assert len(recorder.get_calls()) == 1


def test_timed_model_call_failure_logs_error_and_reraises(log_dir):
    def slow():
        raise TimeoutError("too slow")

    with pytest.raises(TimeoutError):
        logs.timed_model_call("kitchen", "critic", "req_model000002", slow, input_tokens=10)
    line = lines(log_dir / "unit.jsonl")[-1]
    assert line["level"] == "ERROR" and line["outcome"] == "timeout" and recorder.get_calls()[-1]["outcome"] == "timeout"


def test_every_recorded_call_is_logged(log_dir):
    recorder.record("mystery", "suspect", time.time(), 5, 7, "fake", request_id="req_recorded0001")
    line = lines(log_dir / "unit.jsonl")[-1]
    assert line["event"] == "model_call" and line["request_id"] == "req_recorded0001" and line["step"] == "suspect"


# ---- tracing -------------------------------------------------------------------------

def test_tracing_is_a_no_op_without_endpoint(monkeypatch):
    monkeypatch.delenv("TRACE_ENDPOINT", raising=False)
    tracing.shutdown()
    assert not tracing.enabled()
    with tracing.span("game.action", game="quiz") as current:
        assert current is None
    assert tracing.model_span("quiz", "host", "prompt", "reply", time.time()) is None


def test_tracing_exports_spans_with_attributes(monkeypatch):
    sdk = pytest.importorskip("opentelemetry.sdk.trace.export.in_memory_span_exporter")
    exporter = sdk.InMemorySpanExporter()
    monkeypatch.setattr(tracing, "TEST_EXPORTER", exporter)
    monkeypatch.setenv("TRACE_ENDPOINT", "http://127.0.0.1:6006/v1/traces")
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("LLM_MODEL", "fake-model")
    token = recorder.current_request_id.set("req_trace0000001")
    try:
        with tracing.span("POST /games/x/next", game="quiz"):
            tracing.model_span("quiz", "writer", "Write a question about Science", '{"question": "?"}',
                               time.time() - 0.2, 40, 12)
    finally:
        recorder.current_request_id.reset(token)
        tracing.shutdown()
    spans = {span.name: span for span in exporter.get_finished_spans()}
    model = spans["quiz.writer"]
    assert model.attributes["request_id"] == "req_trace0000001"
    assert model.attributes["game"] == "quiz" and model.attributes["step"] == "writer"
    assert model.attributes["llm.provider"] == "fake" and model.attributes["llm.model"] == "fake-model"
    assert model.attributes["input.value"].startswith("Write a question")
    assert model.attributes["llm.token_count.prompt"] == 40
    assert model.parent is not None and model.parent.span_id == spans["POST /games/x/next"].context.span_id


# ---- one click followed through gateway and game -------------------------------------

@pytest.mark.skipif(not services_available("gateway", "mystery"), reason="service venvs missing")
def test_request_id_followed_from_gateway_to_game_and_no_secrets_logged(tmp_path):
    log_folder = tmp_path / "logs"
    api_key = "sk-test-NEVER-IN-LOGS-1234567890"
    password = "Correct-Horse-Battery-42"
    email = "log.tester@example.com"
    mystery = Service("mystery", LOG_DIR=log_folder, LLM_API_KEY=api_key).start()
    gateway = None
    try:
        gateway = Service("gateway", LOG_DIR=log_folder, LLM_API_KEY=api_key, MYSTERY_URL=mystery.url,
                          KITCHEN_URL="http://127.0.0.1:9", QUIZ_URL="http://127.0.0.1:9",
                          DATABASE_URL=f"sqlite:///{(tmp_path / 'gateway.db').as_posix()}").start()
        with httpx.Client(base_url=gateway.url, timeout=60) as http:
            assert http.post("/auth/register", json={"email": email, "username": "log_tester",
                                                         "password": password,
                                                         "password_again": password}).status_code == 201
            assert http.post("/auth/login", json={"email": email, "password": "Wrong-Password-99"}).status_code == 401
            assert http.post("/auth/login", json={"email": email, "password": password}).status_code == 200
            game = http.post("/api/games/mystery/games", headers={"x-request-id": "req_e2enewgame01"}).json()["id"]
            asked = http.post(f"/api/games/mystery/games/{game}/ask", headers={"x-request-id": "req_e2eclick0001"},
                              json={"suspect": "s1", "question": "Where were you at midnight?"})
            assert asked.status_code == 200 and asked.headers["x-request-id"] == "req_e2eclick0001"
            http.post(f"/api/games/mystery/games/{game}/ask", json={"suspect": "s1", "question": ""})
            player = http.get("/api/me").json()["game_id"]
    finally:
        if gateway:
            gateway.stop()
        mystery.stop()
    gateway_lines = lines(log_folder / "gateway.jsonl")
    mystery_lines = lines(log_folder / "mystery.jsonl")
    click_gateway = [line for line in gateway_lines if line["request_id"] == "req_e2eclick0001"]
    click_mystery = [line for line in mystery_lines if line["request_id"] == "req_e2eclick0001"]
    assert click_gateway and click_mystery
    assert any(line["event"] == "model_call" and line["game"] == "mystery" for line in click_mystery)
    assert all(line["player_id"] == player for line in click_gateway + click_mystery if line.get("player_id"))
    assert any(line["event"] == "login_failed" for line in gateway_lines)
    assert any(line["event"] == "invalid_input" for line in gateway_lines + mystery_lines)
    everything = "".join(path.read_text(encoding="utf-8") for path in log_folder.iterdir())
    everything += (gateway.data_dir / "gateway.out").read_text(encoding="utf-8")
    everything += (mystery.data_dir / "mystery.out").read_text(encoding="utf-8")
    for secret in (password, "Wrong-Password-99", api_key, gateway.env["INTERNAL_SECRET"], gateway.env["JWT_SECRET"],
                   email):
        assert secret not in everything


def test_developer_env_file_is_ignored_in_player_mode_and_tests(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    probe = ("import os, sys; sys.path.insert(0, r'%s'); import dotenv; loaded = []; "
             "dotenv.load_dotenv = lambda *a, **k: loaded.append(1); import arcade; print(len(loaded))") % (root / "shared")
    def run(**env):
        base = {k: v for k, v in os.environ.items() if k not in ("ARCADE_MODE", "ARCADE_NO_DOTENV")}
        return subprocess.run([sys.executable, "-c", probe], env={**base, **env}, capture_output=True, text=True).stdout.strip()
    assert run() == "1"
    assert run(ARCADE_MODE="player") == "0"
    assert run(ARCADE_NO_DOTENV="1") == "0"


def test_unknown_usage_is_logged_as_null_not_zero():
    line = logs.log_model_call({"game": "kitchen", "step": "critic", "input_tokens": None, "output_tokens": None,
                                "seconds": 30.2, "outcome": "error", "retries": 1, "model": "m1"})
    assert line["input_tokens"] is None and line["output_tokens"] is None and line["cost_usd"] is None
