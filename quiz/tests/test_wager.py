"""The final wager round (Decision 127): server-timed wagers, code-only AI bets, one settlement."""
import engine
import fake_model
import main
import rules
from conftest import headers


def post(client, game, action, body=None):
    return client.post(f"/games/{game}/{action}", json=body, headers=headers())


def right_option(view):
    return next(i for i, text in enumerate(view["question"]["options"]) if text in fake_model.QUIZ_KNOWN)


def to_final(client, game):
    """Play the normal rounds answering correctly (so the player has points to wager), then open the wager."""
    for _ in range(rules.ROUNDS - 1):
        asked = post(client, game, "next").json()
        post(client, game, "answer", {"choice": right_option(asked)})
        post(client, game, "finish")
    return post(client, game, "next").json()


class Clock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


def test_wager_phase_comes_before_the_question(client, game):
    view = to_final(client, game)
    assert view["phase"] == "wager" and view["question"] is None and view["final_round"] is True
    wager = view["wager"]
    assert wager["open"] and wager["max"] == view["scores"]["player"] and wager["wagers"] is None
    assert 0 < wager["seconds_left"] <= rules.WAGER_SECONDS
    # No question and no answer while wagers are open.
    assert post(client, game, "answer", {"choice": 0}).json()["code"] == "no_question"
    assert post(client, game, "next").json()["code"] == "wager_open"


def test_wager_bounds(client, game):
    view = to_final(client, game)
    most = view["wager"]["max"]
    assert most > 0
    assert post(client, game, "wager", {"amount": most + 1}).json()["code"] == "bad_wager"
    assert post(client, game, "wager", {"amount": -1}).status_code == 422
    assert post(client, game, "wager", {"amount": 2.5}).status_code == 422
    assert post(client, game, "wager", {"amount": "5"}).status_code == 422
    locked = post(client, game, "wager", {"amount": most}).json()
    assert locked["wager"]["locked"] and locked["wager"]["player"] == most
    assert locked["wager"]["wagers"] is not None  # every wager locked: the bets are shown
    again = post(client, game, "wager", {"amount": 0})
    assert again.status_code == 409 and again.json()["code"] == "wager_locked"


def test_missing_wager_at_deadline_is_zero(client, game, monkeypatch):
    clock = Clock()
    monkeypatch.setattr(engine, "clock", clock)
    to_final(client, game)
    clock.now += rules.WAGER_SECONDS + rules.GRACE_SECONDS + 1
    late = post(client, game, "wager", {"amount": 5})
    assert late.status_code == 409 and late.json()["code"] == "wager_closed"
    shown = post(client, game, "next").json()
    assert shown["phase"] == "asking" and shown["wager"]["player"] == 0
    # The answer timer starts only now, after wagers locked and the question is ready.
    assert shown["seconds_left"] == rules.ANSWER_SECONDS


def test_zero_wager_keeps_the_score_either_way(client, game):
    view = to_final(client, game)
    before = view["scores"]["player"]
    post(client, game, "wager", {"amount": 0})
    post(client, game, "next")
    post(client, game, "answer", {"choice": 3})
    done = post(client, game, "finish").json()
    assert done["scores"]["player"] == before


def test_final_score_calculation_right_and_wrong(client, game):
    view = to_final(client, game)
    previous = view["scores"]
    post(client, game, "wager", {"amount": 10})
    asked = post(client, game, "next").json()
    post(client, game, "answer", {"choice": right_option(asked)})
    done = post(client, game, "finish").json()
    entry = done["history"][-1]
    assert entry["wagers"]["player"] == 10 and entry["previous"] == previous
    assert done["scores"]["player"] == previous["player"] + 10
    for name in ("rookie", "professor", "joker"):
        stake = entry["wagers"][name]
        won = entry["contestants"][name]["choice"] == entry["correct"]
        assert done["scores"][name] == previous[name] + (stake if won else -stake)


def test_wrong_or_unanswered_final_loses_the_wager(client, game):
    view = to_final(client, game)
    previous = view["scores"]["player"]
    post(client, game, "wager", {"amount": previous})
    post(client, game, "next")
    done = post(client, game, "finish").json()  # no answer
    assert done["scores"]["player"] == 0 and done["status"] == "finished"


def test_settlement_happens_once(client, game, reported):
    to_final(client, game)
    post(client, game, "wager", {"amount": 10})
    post(client, game, "next")
    done = post(client, game, "finish").json()
    assert post(client, game, "finish").status_code == 409
    again = client.get(f"/games/{game}", headers=headers()).json()
    assert again["scores"] == done["scores"] and len(reported) == 1


def test_ai_wagers_use_only_scores_and_profile():
    assert rules.ai_wager("rookie", {"player": 30, "rookie": 0, "professor": 40, "joker": 10}) == 0
    careful = rules.ai_wager("professor", {"player": 10, "rookie": 10, "professor": 40, "joker": 0})
    assert careful == 0  # a lead nobody can catch
    joker = rules.ai_wager("joker", {"player": 40, "rookie": 20, "professor": 30, "joker": 30})
    assert 0 <= joker <= 30 and joker % rules.WAGER_STEP == 0 and joker >= 25
    for name in ("rookie", "professor", "joker"):
        for mine in range(0, 50, 10):
            amount = rules.ai_wager(name, {"player": 20, "rookie": mine, "professor": mine, "joker": mine})
            assert 0 <= amount <= mine


def test_ai_wagers_are_not_shown_until_locked_and_never_see_the_question(client, game):
    view = to_final(client, game)
    assert view["wager"]["wagers"] is None
    fake_model.clear_prompts()
    post(client, game, "wager", {"amount": 0})
    assert fake_model.PROMPTS == []  # no model call for wagers


def test_question_failure_keeps_scores_and_wagers_for_a_retry(client, game):
    to_final(client, game)
    post(client, game, "wager", {"amount": 10})
    saved = client.get(f"/games/{game}", headers=headers()).json()
    fake_model.set_failure("quiz", "writer", "error")
    try:
        failed = post(client, game, "next")
    finally:
        fake_model.clear_failures()
    assert failed.status_code == 503
    after = client.get(f"/games/{game}", headers=headers()).json()
    assert after["phase"] == "wager" and after["scores"] == saved["scores"]
    assert after["wager"]["player"] == 10 and after["wager"]["settled"] is False
    retried = post(client, game, "next").json()
    assert retried["phase"] == "asking" and retried["wager"]["player"] == 10


def test_wager_state_survives_a_restart(client, game, tmp_path):
    to_final(client, game)
    post(client, game, "wager", {"amount": 5})
    path = main.get_store().path
    main.reset_store(path)
    view = client.get(f"/games/{game}", headers=headers()).json()
    assert view["wager"]["locked"] and view["wager"]["player"] == 5 and view["phase"] == "wager"


def test_tied_champions_are_all_named():
    assert rules.champions({"player": 30, "rookie": 30, "professor": 10, "joker": 0}) == ["player", "rookie"]


def test_profiles_are_distinct():
    styles = {profile["style"] for profile in rules.PROFILES.values()}
    timing = {profile["think_ms"] for profile in rules.PROFILES.values()}
    assert len(styles) == len(timing) == 3
