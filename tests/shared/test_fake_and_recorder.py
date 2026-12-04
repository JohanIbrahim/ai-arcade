import json
import threading
import time

import pytest

import fake_model
import recorder

STEPS = {
    "mystery": ["suspect", "atmosphere", "consult"],
    "kitchen": ["inspector", "chef", "nutritionist", "critic"],
    "quiz": ["writer", "fact_checker", "host", "rookie", "professor", "joker"],
}


@pytest.mark.parametrize("game,step", [(g, s) for g, steps in STEPS.items() for s in steps])
def test_every_step_has_an_answer(game, step):
    reply = fake_model.fake_reply(game, step, "hello")
    assert isinstance(reply, str) and reply.strip()


def test_default_step():
    assert fake_model.fake_reply("mystery")


def test_json_steps_parse():
    for game, step in [("kitchen", "inspector"), ("kitchen", "chef"), ("kitchen", "nutritionist"),
                       ("kitchen", "critic"), ("quiz", "writer"), ("quiz", "rookie")]:
        json.loads(fake_model.fake_reply(game, step))


def test_answer_can_be_a_function_of_the_prompt():
    assert "Confess" in fake_model.fake_reply("mystery", "suspect", "Please confess now")


def test_prompts_are_captured():
    fake_model.fake_reply("quiz", "host", "PROMPT TEXT")
    assert ("quiz", "host", "PROMPT TEXT") in fake_model.PROMPTS


def test_fake_usage_estimates_tokens():
    assert fake_model.fake_usage("", "") == {"input_tokens": 1, "output_tokens": 1}
    assert fake_model.fake_usage("a" * 40, "b" * 8) == {"input_tokens": 10, "output_tokens": 2}


def test_override_is_temporary():
    with fake_model.fake_override("kitchen", "critic", '{"score": 2, "reason": "bland"}'):
        assert json.loads(fake_model.fake_reply("kitchen", "critic"))["score"] == 2
    assert json.loads(fake_model.fake_reply("kitchen", "critic"))["score"] == 8


def test_override_with_function():
    with fake_model.fake_override("mystery", "suspect", lambda prompt: prompt.upper()):
        assert fake_model.fake_reply("mystery", "suspect", "abc") == "ABC"


def test_failure_injection():
    fake_model.set_failure("quiz", "writer", "timeout")
    with pytest.raises(TimeoutError):
        fake_model.fake_reply("quiz", "writer")
    fake_model.set_failure("quiz", "writer", "error")
    with pytest.raises(fake_model.FakeModelError):
        fake_model.fake_reply("quiz", "writer")
    fake_model.set_failure("quiz", "writer", "unreadable")
    with pytest.raises(json.JSONDecodeError):
        json.loads(fake_model.fake_reply("quiz", "writer"))
    fake_model.set_failure("quiz", "writer", None)
    json.loads(fake_model.fake_reply("quiz", "writer"))


def test_bad_failure_kind_rejected():
    with pytest.raises(ValueError):
        fake_model.set_failure("quiz", "writer", "explode")


def test_fake_leaky_parrots_secret_lines(monkeypatch):
    prompt = "You are a suspect.\nSECRET: the butler did it\nKEY: 2\nSOLUTION: candlestick\nnormal line"
    assert "the butler" not in fake_model.fake_reply("mystery", "suspect", prompt)
    monkeypatch.setenv("FAKE_LEAKY", "1")
    reply = fake_model.fake_reply("mystery", "suspect", prompt)
    assert "SECRET: the butler did it" in reply
    assert "KEY: 2" in reply
    assert "SOLUTION: candlestick" in reply
    assert "normal line" not in reply


def test_recorder_fields():
    started = time.time() - 0.5
    entry = recorder.record("quiz", "writer", started, 100, 20, "fake", run=3, request_id="req_x", player_id="TQ-1")
    assert set(entry) >= {"game", "step", "started", "ended", "seconds", "input_tokens", "output_tokens",
                          "model", "outcome", "retries", "run", "request_id", "player_id"}
    assert entry["outcome"] == "ok" and entry["retries"] == 0
    assert entry["ended"] >= started and entry["seconds"] >= 0.5
    assert recorder.get_calls() == [entry]
    assert recorder.get_calls(run=3) == [entry]
    assert recorder.get_calls(run=4) == []


def test_recorder_reads_context_vars():
    tokens = (recorder.current_run.set("7"), recorder.current_request_id.set("req_ctx"),
              recorder.current_player.set("TQ-CTX"))
    try:
        entry = recorder.record("mystery", "suspect", time.time(), 1, 1, "fake")
    finally:
        recorder.current_run.reset(tokens[0])
        recorder.current_request_id.reset(tokens[1])
        recorder.current_player.reset(tokens[2])
    assert (entry["run"], entry["request_id"], entry["player_id"]) == ("7", "req_ctx", "TQ-CTX")


def test_recorder_thread_safe():
    def worker():
        for _ in range(200):
            recorder.record("kitchen", "chef", time.time(), 1, 1, "fake")

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(recorder.get_calls()) == 1600


def test_recorder_persists_jsonl(tmp_path, monkeypatch):
    path = tmp_path / "calls" / "calls.jsonl"
    monkeypatch.setenv("CALL_LOG_PATH", str(path))
    recorder.record("quiz", "host", time.time(), 5, 6, "fake", outcome="error", retries=1)
    recorder.record("quiz", "joker", time.time(), 5, 6, "fake")
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [line["step"] for line in lines] == ["host", "joker"]
    assert lines[0]["outcome"] == "error" and lines[0]["retries"] == 1
    recorder.clear_calls()
    assert path.read_text(encoding="utf-8") == ""
    assert recorder.get_calls() == []
