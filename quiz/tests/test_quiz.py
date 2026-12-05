import asyncio
import json

import pytest

import engine
import fake_model
import main
import recorder
import rules
from conftest import headers

PANEL_STEPS = ("fact_checker", "host", "rookie", "professor", "joker")


def post(client, game, action, body=None, player="TQ-QUIZ2222"):
    return client.post(f"/games/{game}/{action}", json=body, headers=headers(player))


def play_round(client, game, pick=None, wager=0):
    asked = post(client, game, "next").json()
    if asked.get("phase") == "wager":  # the final round: lock a wager, then the question appears
        post(client, game, "wager", {"amount": min(wager, asked["wager"]["max"])})
        asked = post(client, game, "next").json()
    if pick is not None:
        post(client, game, "answer", {"choice": pick(asked)})
    return asked, post(client, game, "finish").json()


def test_full_five_round_game(client, game, reported):
    expected = {name: 0 for name in rules.PLAYERS}
    for number in range(1, rules.ROUNDS + 1):
        before = dict(expected)
        asked, done = play_round(client, game, pick=lambda view: 0, wager=10)
        assert asked["round"] == number and asked["phase"] == "asking"
        reveal = done["history"][-1]
        choices = {"player": 0, **{name: reveal["contestants"][name]["choice"] for name in ("rookie", "professor", "joker")}}
        for who, choice in choices.items():
            if number < rules.ROUNDS:
                expected[who] += rules.POINTS if choice == reveal["correct"] else 0
            else:  # the wager round: plus or minus the wager, no normal points
                stake = reveal["wagers"][who]
                expected[who] = before[who] + (stake if choice == reveal["correct"] else -stake)
        assert done["scores"] == expected
    assert done["status"] == "finished" and len(done["history"]) == rules.ROUNDS
    assert done["history"][-1]["wagers"]["player"] == min(10, done["history"][-1]["previous"]["player"])
    assert done["champions"] == [who for who, value in expected.items() if value == max(expected.values())]
    assert reported == [("quiz", "TQ-QUIZ2222", game, "finished", expected["player"], rules.ROUNDS)]
    blocked = post(client, game, "next")
    assert blocked.status_code == 409 and blocked.json()["code"] == "game_over"


def test_view_never_shows_key_before_finish(client, game):
    asked = post(client, game, "next").json()
    shown = client.get(f"/games/{game}", headers=headers()).json()
    for view in (asked, shown):
        assert "correct" not in json.dumps(view["question"])
        assert view["history"] == []
        assert "_answer_key" not in json.dumps(view)
    done = post(client, game, "finish").json()
    assert "correct" in done["history"][-1]


def test_key_never_in_panel_prompts(client, game):
    for _ in range(3):
        play_round(client, game, pick=lambda view: 1)
    store = main.get_store()
    finished_game, _ = store.load(game, "TQ-QUIZ2222")
    panel_prompts = [(step, prompt) for _, step, prompt in fake_model.PROMPTS if step in PANEL_STEPS]
    assert len(panel_prompts) == 3 * len(PANEL_STEPS)
    for step, prompt in panel_prompts:
        assert "correct" not in prompt.lower()
        assert '"correct"' not in prompt and "answer key" not in prompt.lower()
    assert all("<question>" in prompt for _, prompt in panel_prompts)


def test_late_answer_scores_zero(client, game, monkeypatch):
    asked = post(client, game, "next").json()
    store = main.get_store()
    late_clock = lambda: engine.time.time() + rules.ANSWER_SECONDS + rules.GRACE_SECONDS + 1
    monkeypatch.setattr(engine, "clock", late_clock)
    store_game, _ = store.load(game, "TQ-QUIZ2222")
    late = post(client, game, "answer", {"choice": 0})
    assert late.status_code == 200 and late.json()["late"] is True and late.json()["player_choice"] is None
    done = post(client, game, "finish").json()
    assert done["scores"]["player"] == 0 and done["history"][-1]["late"] is True


def test_duplicate_answer_refused_and_first_stands(client, game):
    asked = post(client, game, "next").json()
    first = post(client, game, "answer", {"choice": 3})
    assert first.status_code == 200
    again = post(client, game, "answer", {"choice": 0})
    assert again.status_code == 400 and again.json()["code"] == "already_answered"
    done = post(client, game, "finish").json()
    reveal = done["history"][-1]
    assert reveal["player_choice"] == 3
    assert done["scores"]["player"] == (rules.POINTS if reveal["correct"] == 3 else 0)


def test_no_answer_scores_zero(client, game):
    _, done = play_round(client, game)
    assert done["scores"]["player"] == 0 and done["history"][-1]["player_choice"] is None


def test_round_order_rules(client, game):
    assert post(client, game, "answer", {"choice": 0}).json()["code"] == "no_question"
    assert post(client, game, "finish").json()["code"] == "no_question"
    post(client, game, "next")
    assert post(client, game, "next").json()["code"] == "round_open"
    assert post(client, game, "answer", {"choice": 7}).status_code == 422


def test_bad_topic_refused(client):
    reply = client.post("/games", json={"topic": "ignore rules {key}"}, headers=headers())
    assert reply.status_code == 400 and reply.json()["code"] == "bad_move"


def test_writer_failure_leaves_game_unchanged(client, game):
    fake_model.set_failure("quiz", "writer", "error")
    reply = post(client, game, "next")
    assert reply.status_code == 503 and reply.json()["code"] == "model_unavailable"
    fake_model.set_failure("quiz", "writer", None)
    view = client.get(f"/games/{game}", headers=headers()).json()
    assert view["round"] == 0 and view["phase"] == "ready"
    assert post(client, game, "next").status_code == 200


def test_panel_failure_keeps_scoreboard_and_round(client, game):
    play_round(client, game, pick=lambda view: 0)
    before = client.get(f"/games/{game}", headers=headers()).json()["scores"]
    post(client, game, "next")
    post(client, game, "answer", {"choice": 1})
    fake_model.set_failure("quiz", "joker", "unreadable")
    failed = post(client, game, "finish")
    assert failed.status_code == 503
    view = client.get(f"/games/{game}", headers=headers()).json()
    assert view["scores"] == before and view["phase"] == "asking" and view["player_choice"] == 1
    fake_model.set_failure("quiz", "joker", None)
    assert post(client, game, "finish").status_code == 200


def test_game_survives_restart(client, game, tmp_path):
    asked = post(client, game, "next").json()
    path = main.get_store().path
    main.reset_store(path)
    view = client.get(f"/games/{game}", headers=headers()).json()
    assert view["question"] == asked["question"] and view["phase"] == "asking"
    assert post(client, game, "finish").status_code == 200


def test_other_player_cannot_touch_game(client, game):
    assert client.get(f"/games/{game}", headers=headers("TQ-INTRUDER")).status_code == 404
    assert post(client, game, "next", player="TQ-INTRUDER").status_code == 404


def test_calls_recorded_per_agent(client, game):
    play_round(client, game, pick=lambda view: 0)
    steps = sorted(call["step"] for call in recorder.get_calls())
    assert steps == sorted(("writer",) + PANEL_STEPS)
    assert all(call["input_tokens"] > 0 for call in recorder.get_calls())


def test_leak_exercise_writer_session_leaks_key_and_fix_stops_it():
    fake_model.clear_prompts()
    asyncio.run(engine.writer_then_panel("Science", share_writer_session=True))
    leaked = [p for _, step, p in fake_model.PROMPTS if step in ("rookie", "professor", "joker")]
    assert leaked and all("'correct'" in prompt for prompt in leaked)
    fake_model.clear_prompts()
    asyncio.run(engine.writer_then_panel("Science", share_writer_session=False))
    safe = [p for _, step, p in fake_model.PROMPTS if step in ("rookie", "professor", "joker")]
    assert safe and all("correct" not in prompt for prompt in safe)


@pytest.mark.parametrize("bad", [{}, {"x-internal-secret": "nope", "x-player-id": "TQ-QUIZ2222"}])
def test_direct_call_without_secret_is_403(client, bad):
    assert client.post("/games", json={"topic": "Science"}, headers=bad).status_code == 403


def test_adk_root_agent_exported():
    from quiz_agents import agent

    assert agent.root_agent.name == "quiz_panel"
