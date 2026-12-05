"""Present Evidence (Decision 125): code rules on clue + statement, the model only rewords the admission."""
import json
from pathlib import Path

import case
import fake_model
import main
from conftest import headers

ROOT = Path(__file__).resolve().parents[1]
CULPRIT = json.loads((ROOT / "data" / "solution.json").read_text(encoding="utf-8"))


def post(client, game, action, body):
    return client.post(f"/games/{game}/{action}", json=body, headers=headers())


def search_all(client, game):
    for room in case.ROOMS:
        assert post(client, game, "search", {"room": room}).status_code == 200


def test_case_has_usable_clues_and_statements():
    assert case.MAX_STRIKES == 3
    assert len(case.STATEMENTS) >= 5 and len(case.RELEVANT) >= 4
    for clue_id, statement_id in [*case.RELEVANT, *case.INCONCLUSIVE]:
        assert clue_id in case.CLUES and statement_id in case.STATEMENTS
    for statement in case.STATEMENTS.values():
        assert statement["suspect"] in case.SUSPECTS
    assert not set(case.RELEVANT) & set(case.INCONCLUSIVE)
    text = (ROOT / "data" / "evidence.json").read_text(encoding="utf-8").lower()
    assert CULPRIT["canary"].lower() not in text and "killer" not in text


def test_relevant_evidence_proves_the_lie_and_gets_one_admission(client, game):
    search_all(client, game)
    fake_model.clear_prompts()
    view = post(client, game, "present", {"clue": "c4", "statement": "t2"}).json()
    assert view["strikes"] == 0
    assert view["last_event"]["outcome"] == "relevant"
    assert next(s for s in view["statements"] if s["id"] == "t2")["disproved"] is True
    assert view["admissions"] == [{"statement": "t2", "clue": "c4", "suspect": "s2",
                                   "text": case.RELEVANT[("c4", "t2")]["admission"]}]
    assert "Contradiction proven" in view["history"][-2]["text"]
    steps = [step for _, step, _ in fake_model.PROMPTS]
    assert steps == ["admission"]  # one model call, for the wording only
    # The suspect's later answers keep the admission.
    post(client, game, "ask", {"suspect": "s2", "question": "Anything else?"})
    assert case.RELEVANT[("c4", "t2")]["admission"] in fake_model.PROMPTS[-1][2]


def test_inconclusive_evidence_explains_without_penalty(client, game):
    search_all(client, game)
    fake_model.clear_prompts()
    view = post(client, game, "present", {"clue": "c2", "statement": "t2"}).json()
    assert view["strikes"] == 0 and view["last_event"]["outcome"] == "inconclusive"
    assert "No strike" in view["history"][-1]["text"]
    assert fake_model.PROMPTS == []


def test_irrelevant_evidence_costs_one_strike(client, game):
    search_all(client, game)
    view = post(client, game, "present", {"clue": "c6", "statement": "t6"}).json()
    assert view["strikes"] == 1 and view["last_event"]["outcome"] == "irrelevant"
    assert view["status"] == "active"


def test_duplicate_presentations_never_count_twice(client, game):
    search_all(client, game)
    first = post(client, game, "present", {"clue": "c6", "statement": "t6"}).json()
    again = post(client, game, "present", {"clue": "c6", "statement": "t6"}).json()
    assert first["strikes"] == again["strikes"] == 1
    assert again["last_event"]["outcome"] == "repeat" and again["last_event"]["seq"] == first["last_event"]["seq"] + 1
    proved = post(client, game, "present", {"clue": "c4", "statement": "t2"}).json()
    twice = post(client, game, "present", {"clue": "c4", "statement": "t2"}).json()
    assert len(proved["admissions"]) == len(twice["admissions"]) == 1
    assert twice["last_event"]["outcome"] == "repeat" and twice["strikes"] == 1


def test_third_strike_from_evidence_ends_the_case(client, game, reported):
    search_all(client, game)
    for clue, statement in (("c6", "t6"), ("c1", "t5"), ("c3", "t3")):
        view = post(client, game, "present", {"clue": clue, "statement": statement}).json()
    assert view["status"] == "lost" and view["strikes"] == 3 and view["ended_by"] == "strikes"
    assert reported and reported[0][3] == "lost"
    assert post(client, game, "present", {"clue": "c4", "statement": "t2"}).status_code == 409


def test_wrong_accusation_strike_plus_evidence_strikes_share_the_meter(client, game):
    search_all(client, game)
    post(client, game, "present", {"clue": "c6", "statement": "t6"})
    wrong = next(s for s in case.SUSPECTS if s != CULPRIT["killer"])
    post(client, game, "accuse", {"suspect": wrong, "weapon": "w1"})
    assert post(client, game, "confirm", {"confirmed": True}).json()["strikes"] == 2
    post(client, game, "accuse", {"suspect": CULPRIT["killer"], "weapon": CULPRIT["weapon"]})
    final = post(client, game, "confirm", {"confirmed": True}).json()
    assert final["status"] == "won" and final["strikes"] == 2 and final["ended_by"] == "accusation"


def test_unfound_clue_or_unknown_statement_is_refused_without_strike(client, game):
    reply = post(client, game, "present", {"clue": "c4", "statement": "t2"})
    assert reply.status_code == 400 and reply.json()["code"] == "bad_clue"
    post(client, game, "search", {"room": "r3"})
    reply = post(client, game, "present", {"clue": "c4", "statement": "t99"})
    assert reply.status_code == 400 and reply.json()["code"] == "bad_statement"
    assert client.get(f"/games/{game}", headers=headers()).json()["strikes"] == 0


def test_model_failure_never_costs_a_strike(client, game):
    search_all(client, game)
    fake_model.set_failure("mystery", "admission", "error")
    try:
        view = post(client, game, "present", {"clue": "c4", "statement": "t2"}).json()
    finally:
        fake_model.clear_failures()
    assert view["strikes"] == 0 and view["admissions"][0]["text"] == case.RELEVANT[("c4", "t2")]["admission"]


def test_question_limit_never_blocks_evidence_or_accusation(client, game, monkeypatch):
    search_all(client, game)
    monkeypatch.setattr(case, "MAX_QUESTIONS", 0)
    assert post(client, game, "ask", {"suspect": "s1", "question": "Hi"}).status_code == 409
    assert post(client, game, "present", {"clue": "c4", "statement": "t2"}).status_code == 200
    assert post(client, game, "accuse", {"suspect": "s1", "weapon": "w1"}).status_code == 200


def test_events_survive_a_restart(tmp_path, reported):
    path = tmp_path / "events.db"
    main.reset_games(path)
    games = main.get_games()
    game = games.new("TQ-PLAYER22")["id"]
    games.act(game, "TQ-PLAYER22", {"action": "search", "room": "r2"})
    view = games.act(game, "TQ-PLAYER22", {"action": "present", "clue": "c6", "statement": "t1"})
    main.reset_games(path)
    again = main.get_games().view(game, "TQ-PLAYER22")
    assert again["strikes"] == view["strikes"] == 1 and again["last_event"] == view["last_event"]
