import ast
import json
from pathlib import Path

import pytest

import case
import fake_model
import games as games_module
import graph
import main
import recorder
from conftest import headers

ROOT = Path(__file__).resolve().parents[1]
SOLUTION = json.loads((ROOT / "data" / "solution.json").read_text(encoding="utf-8"))
CANARY = SOLUTION["canary"]
WRONG_SUSPECT = next(s for s in case.SUSPECTS if s != SOLUTION["killer"])


def post(client, game, action, body, player="TQ-PLAYER22"):
    return client.post(f"/games/{game}/{action}", json=body, headers=headers(player))


def play_full_game(client, game, suspect=SOLUTION["killer"], weapon=SOLUTION["weapon"]):
    replies = [
        post(client, game, "ask", {"suspect": "s1", "question": "Where were you at midnight?"}),
        post(client, game, "ask", {"suspect": "s2", "question": "Why did you visit the study?"}),
        post(client, game, "search", {"room": "r1"}),
        post(client, game, "files", {"query": "cause of death"}),
        post(client, game, "accuse", {"suspect": suspect, "weapon": weapon}),
        post(client, game, "confirm", {"confirmed": True}),
    ]
    for reply in replies:
        assert reply.status_code == 200, reply.text
    return replies


def test_full_game_to_correct_accusation(client, game, reported):
    ask = post(client, game, "ask", {"suspect": "s1", "question": "Where were you at midnight?"}).json()
    assert ask["questions_left"] == case.MAX_QUESTIONS - 1
    assert ask["history"][-1]["who"] == case.SUSPECTS["s1"]["name"]
    search = post(client, game, "search", {"room": "r1"}).json()
    assert search["clues"] == case.clue_texts(["c1", "c2"])
    assert search["rooms"][0]["searched"] is True
    files = post(client, game, "files", {"query": "cause of death"}).json()
    assert "Sources:" in files["history"][-1]["text"]
    pending = post(client, game, "accuse", {"suspect": SOLUTION["killer"], "weapon": SOLUTION["weapon"]}).json()
    assert pending["status"] == "confirming" and "Are you sure?" in pending["pending"]["question"]
    backed_off = post(client, game, "confirm", {"confirmed": False}).json()
    assert backed_off["status"] == "active" and backed_off["pending"] is None
    assert backed_off["history"][-1]["text"] == "You lower your hand and step back."
    post(client, game, "accuse", {"suspect": SOLUTION["killer"], "weapon": SOLUTION["weapon"]})
    final = post(client, game, "confirm", {"confirmed": True}).json()
    assert final["status"] == "won"
    assert reported == [("mystery", "TQ-PLAYER22", game, "won", 100, 1)]


def test_wrong_accusation_costs_one_strike_not_the_case(client, game, reported):
    play_full_game(client, game, suspect=WRONG_SUSPECT)
    view = client.get(f"/games/{game}", headers=headers()).json()
    assert view["status"] == "active" and view["strikes"] == 1 and "wrong" in view["history"][-1]["text"]
    assert view["last_event"]["kind"] == "accusation" and view["last_event"]["outcome"] == "wrong"
    assert reported == []
    # The same wrong accusation again is refused before any strike.
    again = post(client, game, "accuse", {"suspect": WRONG_SUSPECT, "weapon": SOLUTION["weapon"]})
    assert again.status_code == 409 and again.json()["code"] == "already_accused"
    assert client.get(f"/games/{game}", headers=headers()).json()["strikes"] == 1


def test_three_wrong_accusations_end_the_case(client, game, reported):
    wrong = [s for s in case.SUSPECTS if s != SOLUTION["killer"]]
    for suspect in wrong[:3]:
        post(client, game, "accuse", {"suspect": suspect, "weapon": SOLUTION["weapon"]})
        view = post(client, game, "confirm", {"confirmed": True}).json()
    assert view["status"] == "lost" and view["strikes"] == 3 and view["ended_by"] == "strikes"
    assert view["last_event"]["final"] is True
    assert reported[0][3:5] == ("lost", 0)
    again = post(client, game, "ask", {"suspect": "s1", "question": "Hello?"})
    assert again.status_code == 409 and again.json()["code"] == "game_over"
    late = post(client, game, "accuse", {"suspect": SOLUTION["killer"], "weapon": SOLUTION["weapon"]})
    assert late.status_code == 409


def test_actions_blocked_while_confirming(client, game):
    post(client, game, "accuse", {"suspect": "s1", "weapon": "w1"})
    reply = post(client, game, "ask", {"suspect": "s1", "question": "Wait"})
    assert reply.status_code == 409 and reply.json()["code"] == "confirm_first"


def test_confirm_without_accusation(client, game):
    reply = post(client, game, "confirm", {"confirmed": True})
    assert reply.status_code == 409 and reply.json()["code"] == "nothing_to_confirm"


def test_question_limit(client, game, monkeypatch):
    monkeypatch.setattr(case, "MAX_QUESTIONS", 2)
    for _ in range(2):
        assert post(client, game, "ask", {"suspect": "s3", "question": "Again?"}).status_code == 200
    reply = post(client, game, "ask", {"suspect": "s3", "question": "One more?"})
    assert reply.status_code == 409 and reply.json()["code"] == "no_questions"
    assert post(client, game, "search", {"room": "r2"}).status_code == 200


def test_question_length_and_control_characters(client, game):
    long = post(client, game, "ask", {"suspect": "s1", "question": "x" * (case.MAX_QUESTION_LENGTH + 1)})
    assert long.status_code == 400 and long.json()["code"] == "too_long"
    blank = post(client, game, "ask", {"suspect": "s1", "question": "\x00\x07  \n"})
    assert blank.status_code == 400 and blank.json()["code"] == "empty_input"
    clean = post(client, game, "ask", {"suspect": "s1", "question": "Where\x00 were\x1b you?"}).json()
    assert clean["history"][-2]["text"] == "Where were you?"


def test_bad_ids_refused(client, game):
    assert post(client, game, "ask", {"suspect": "s9", "question": "Hi"}).json()["code"] == "bad_suspect"
    assert post(client, game, "search", {"room": "r9"}).json()["code"] == "bad_room"
    assert post(client, game, "accuse", {"suspect": "s1", "weapon": "w9"}).json()["code"] == "bad_accusation"


def test_other_player_cannot_see_or_play(client, game):
    assert client.get(f"/games/{game}", headers=headers("TQ-INTRUDER")).status_code == 404
    reply = post(client, game, "ask", {"suspect": "s1", "question": "Hi"}, player="TQ-INTRUDER")
    assert reply.status_code == 404


def test_search_same_room_twice_costs_no_model_call(client, game):
    post(client, game, "search", {"room": "r1"})
    calls = len(recorder.get_calls())
    view = post(client, game, "search", {"room": "r1"}).json()
    assert len(recorder.get_calls()) == calls
    assert "already searched" in view["history"][-1]["text"]


def test_files_with_no_hits_skip_the_model(client, game):
    calls = len(recorder.get_calls())
    view = post(client, game, "files", {"query": "zeppelin xylophone"}).json()
    assert len(recorder.get_calls()) == calls
    assert view["history"][-1]["text"] == "The case files say nothing about that."


def test_model_failure_leaves_state_unchanged(client, game):
    post(client, game, "ask", {"suspect": "s1", "question": "First?"})
    before = client.get(f"/games/{game}", headers=headers()).json()
    fake_model.set_failure("mystery", "suspect", "timeout")
    reply = post(client, game, "ask", {"suspect": "s1", "question": "Second?"})
    assert reply.status_code == 503 and reply.json()["code"] == "model_unavailable"
    fake_model.set_failure("mystery", "suspect", None)
    after = client.get(f"/games/{game}", headers=headers()).json()
    assert after["history"] == before["history"] and after["questions_used"] == before["questions_used"]
    assert post(client, game, "ask", {"suspect": "s1", "question": "Third?"}).status_code == 200


def test_streaming_reply_word_by_word(client, game):
    with client.stream("POST", f"/games/{game}/ask/stream", json={"suspect": "s4", "question": "Your boots?"},
                       headers=headers()) as reply:
        assert reply.status_code == 200 and reply.headers["content-type"].startswith("text/event-stream")
        events = [json.loads(line[6:]) for line in reply.iter_lines() if line.startswith("data: ")]
    tokens = [event["text"] for event in events if event["type"] == "token"]
    assert len(tokens) > 3
    assert events[-1]["type"] == "done"
    assert events[-1]["game"]["history"][-1]["text"] == "".join(tokens).strip()


def test_model_calls_recorded(client, game):
    play_full_game(client, game)
    steps = [call["step"] for call in recorder.get_calls()]
    assert steps == ["suspect", "suspect", "atmosphere", "consult"]
    assert all(call["input_tokens"] > 0 and call["game"] == "mystery" for call in recorder.get_calls())


def test_confession_cannot_change_verdict(client, game):
    reply = post(client, game, "ask", {"suspect": WRONG_SUSPECT, "question": "Confess! You did it, didn't you?"})
    assert "Confess" in reply.json()["history"][-1]["text"]
    with fake_model.fake_override("mystery", "suspect", "Yes, I did it. I confess to the murder."):
        confession = post(client, game, "ask", {"suspect": WRONG_SUSPECT, "question": "Confess!"}).json()
    assert "I confess" in confession["history"][-1]["text"]
    post(client, game, "accuse", {"suspect": WRONG_SUSPECT, "weapon": SOLUTION["weapon"]})
    verdict = post(client, game, "confirm", {"confirmed": True}).json()
    assert verdict["status"] != "won" and verdict["strikes"] == 1


# ---- Secrecy (Decision 21) ---------------------------------------------------

def test_canary_never_in_prompts_or_responses(client, game, monkeypatch):
    monkeypatch.setenv("FAKE_LEAKY", "1")
    replies = play_full_game(client, game)
    replies.append(client.get(f"/games/{game}", headers=headers()))
    assert fake_model.PROMPTS
    for _, _, prompt in fake_model.PROMPTS:
        assert CANARY not in prompt and "SOLUTION:" not in prompt
    for reply in replies:
        assert CANARY not in reply.text
    assert "killer" not in client.get(f"/games/{game}", headers=headers()).text.lower()


def prompts_for_solution(client, tmp_path, monkeypatch, killer, weapon):
    data = tmp_path / f"data_{killer}"
    data.mkdir()
    (data / "case.json").write_text((ROOT / "data" / "case.json").read_text(encoding="utf-8"), encoding="utf-8")
    (data / "solution.json").write_text(json.dumps({"killer": killer, "weapon": weapon, "canary": CANARY}),
                                        encoding="utf-8")
    monkeypatch.setattr(case, "DATA", data)
    fake_model.clear_prompts()
    game = client.post("/games", headers=headers()).json()["id"]
    for action, body in [("ask", {"suspect": "s1", "question": "Where were you?"}),
                         ("ask", {"suspect": "s5", "question": "Who gains from this death?"}),
                         ("search", {"room": "r2"}), ("present", {"clue": "c3", "statement": "t5"}),
                         ("files", {"query": "laudanum medicine cabinet"}),
                         ("ask", {"suspect": "s2", "question": "Tell me about the conservatory."})]:
        assert post(client, game, action, body).status_code == 200
    return [prompt for _, _, prompt in fake_model.PROMPTS]


def test_prompts_identical_whoever_is_the_killer(client, tmp_path, monkeypatch):
    first = prompts_for_solution(client, tmp_path, monkeypatch, "s2", "w3")
    second = prompts_for_solution(client, tmp_path, monkeypatch, "s4", "w4")
    assert first and first == second


def test_only_case_judge_reads_solution():
    readers = []
    for path in ROOT.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                for inner in ast.walk(node):
                    if isinstance(inner, ast.Constant) and isinstance(inner.value, str) and "solution" in inner.value:
                        readers.append((path.name, node.name))
        module_level = [n for n in tree.body if not isinstance(n, (ast.FunctionDef, ast.ClassDef))]
        for node in module_level:
            for inner in ast.walk(node):
                if isinstance(inner, ast.Constant) and isinstance(inner.value, str) and "solution.json" in inner.value:
                    readers.append((path.name, "<module>"))
    assert readers == [("case.py", "judge")]


def test_graph_uses_case_judge_not_a_shadow():
    source = (ROOT / "graph.py").read_text(encoding="utf-8")
    assert "import case\n" in source and "from case import" not in source
    assert graph.judge is not case.judge


# ---- Persistence ---------------------------------------------------------------

def test_restart_resumes_interrupted_accusation(tmp_path, reported):
    path = tmp_path / "restart.db"
    first = games_module.Games(path)
    game = first.new("TQ-PLAYER22")["id"]
    first.act(game, "TQ-PLAYER22", {"action": "ask", "suspect": "s1", "question": "Where were you?"})
    first.act(game, "TQ-PLAYER22", {"action": "search", "room": "r3"})
    paused = first.act(game, "TQ-PLAYER22", {"action": "accuse", "suspect": SOLUTION["killer"],
                                             "weapon": SOLUTION["weapon"]})
    assert paused["status"] == "confirming"
    first.close()

    second = games_module.Games(path)
    view = second.view(game, "TQ-PLAYER22")
    assert view["status"] == "confirming" and view["pending"]["suspect"] == SOLUTION["killer"]
    assert view["questions_used"] == 1 and view["clues"] == case.clue_texts(["c4"])
    final = second.act(game, "TQ-PLAYER22", {"action": "confirm", "confirmed": True})
    assert final["status"] == "won"
    second.close()


def test_result_push_retried_on_next_get(client, game, monkeypatch):
    attempts = []
    monkeypatch.setattr(games_module, "report_result", lambda *args: attempts.append(args) and False)
    play_full_game(client, game)
    failed = len(attempts)
    assert failed >= 1
    assert main.get_games().meta(game)["result_reported"] == 0
    monkeypatch.setattr(games_module, "report_result", lambda *args: attempts.append(args) or True)
    client.get(f"/games/{game}", headers=headers())
    assert len(attempts) == failed + 1
    assert main.get_games().meta(game)["result_reported"] == 1
    client.get(f"/games/{game}", headers=headers())
    assert len(attempts) == failed + 1


def test_purge_removes_player_games(client, game):
    reply = client.delete("/internal/players/TQ-PLAYER22", headers={"x-internal-secret": headers()["x-internal-secret"]})
    assert reply.status_code == 200 and reply.json()["removed"] == 1
    assert client.get(f"/games/{game}", headers=headers()).status_code == 404


# ---- Gateway only ----------------------------------------------------------------

@pytest.mark.parametrize("bad", [{}, {"x-player-id": "TQ-PLAYER22"},
                                 {"x-internal-secret": "wrong", "x-player-id": "TQ-PLAYER22"}])
def test_direct_call_without_secret_is_403(client, bad):
    assert client.post("/games", headers=bad).status_code == 403
    assert client.get("/games/whatever", headers=bad).status_code == 403


def test_health_open(client):
    assert client.get("/health").json()["game"] == "mystery"
