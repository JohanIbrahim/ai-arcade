import json
import sqlite3
import threading
import time
import uuid

from fastapi import HTTPException
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

import case
import guard
import llm
import logs
from arcade import game_db_path, report_result
from graph import build_graph

GAME = "mystery"
FINISHED = ("won", "lost")


def problem(status, message, code):
    return HTTPException(status, {"message": message, "code": code})


def clean_text(text, limit=case.MAX_QUESTION_LENGTH):
    try:
        cleaned = guard.clean_input(text or "", limit=limit + 1)
    except ValueError:
        raise problem(400, "Type a question first.", "empty_input")
    if len(cleaned) > limit:
        raise problem(400, f"Keep it under {limit} characters.", "too_long")
    return cleaned


class Games:
    def __init__(self, path=None):
        self.path = str(path or game_db_path(GAME))
        self.connection = sqlite3.connect(self.path, check_same_thread=False)
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS mystery_games (game_id TEXT PRIMARY KEY, player_id TEXT NOT NULL, "
            "status TEXT NOT NULL, questions_used INTEGER NOT NULL DEFAULT 0, "
            "result_reported INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL)")
        self.connection.execute("CREATE INDEX IF NOT EXISTS mystery_games_player ON mystery_games(player_id)")
        self.connection.commit()
        self.saver = SqliteSaver(self.connection)
        self.graph = build_graph(self.saver)
        self.lock = threading.RLock()
        self.game_locks = {}

    def close(self):
        self.connection.close()

    def config(self, game_id):
        return {"configurable": {"thread_id": game_id}}

    def meta(self, game_id):
        with self.lock:
            row = self.connection.execute(
                "SELECT game_id, player_id, status, questions_used, result_reported FROM mystery_games "
                "WHERE game_id = ?", (game_id,)).fetchone()
        if row is None:
            return None
        return dict(zip(("game_id", "player_id", "status", "questions_used", "result_reported"), row))

    def owned(self, game_id, player_id):
        meta = self.meta(game_id)
        if meta is None or meta["player_id"] != player_id:
            raise problem(404, "No such game.", "not_found")
        return meta

    def game_lock(self, game_id):
        with self.lock:
            return self.game_locks.setdefault(game_id, threading.Lock())

    def save_meta(self, game_id, **fields):
        names = ", ".join(f"{name} = ?" for name in fields)
        with self.lock:
            self.connection.execute(f"UPDATE mystery_games SET {names} WHERE game_id = ?",
                                    (*fields.values(), game_id))
            self.connection.commit()

    def new(self, player_id):
        game_id = uuid.uuid4().hex
        with self.lock:
            self.connection.execute("INSERT INTO mystery_games (game_id, player_id, status, created_at) "
                                    "VALUES (?, ?, 'active', ?)", (game_id, player_id, time.time()))
            self.connection.commit()
        return self.view(game_id, player_id)

    def snapshot(self, game_id):
        state = self.graph.get_state(self.config(game_id))
        values = dict(state.values or {})
        pending = None
        for task in state.tasks or ():
            for item in getattr(task, "interrupts", ()) or ():
                pending = item.value
        return values, pending

    def view(self, game_id, player_id):
        meta = self.owned(game_id, player_id)
        if meta["status"] in FINISHED and not meta["result_reported"]:
            self.push_result(meta)
        values, pending = self.snapshot(game_id)
        used = values.get("questions_used", 0)
        return {
            "id": game_id,
            "title": case.PUBLIC["title"],
            "intro": case.PUBLIC["intro"],
            "suspects": [{"id": s["id"], "name": s["name"], "role": s["role"], "alibi": s["alibi"]}
                         for s in case.PUBLIC["suspects"]],
            "rooms": [{"id": r["id"], "name": r["name"], "searched": r["id"] in values.get("searched", [])}
                      for r in case.PUBLIC["rooms"]],
            "weapons": [{"id": w["id"], "name": w["name"]} for w in case.PUBLIC["weapons"]],
            "clues": case.clue_texts(values.get("clues", [])),
            # Found clues with their ids (for Present Evidence) and the public recorded statements.
            "found_clues": [{"id": clue_id, "text": case.CLUES[clue_id]} for clue_id in values.get("clues", [])
                            if clue_id in case.CLUES],
            "statements": [{"id": s["id"], "suspect": s["suspect"], "text": s["text"],
                            "disproved": s["id"] in values.get("proven", [])} for s in case.EVIDENCE["statements"]],
            "admissions": [dict(item) for item in values.get("admissions", [])],
            "presented": list(values.get("presented", [])),
            "accused": list(values.get("accused", [])),
            "strikes": values.get("strikes", 0),
            "max_strikes": case.MAX_STRIKES,
            "ended_by": values.get("ended_by"),
            "last_event": values.get("last_event"),
            "history": [{"who": line["who"], "text": line["text"]} for line in values.get("history", [])],
            "questions_used": used,
            "questions_left": max(0, case.MAX_QUESTIONS - used),
            "tokens_used": values.get("tokens_used", 0),
            "steps_used": values.get("steps_used", 0),
            "steps_left": max(0, guard.MAX_STEPS - values.get("steps_used", 0)),
            "status": meta["status"],
            "pending": pending,
        }

    def check_turn(self, meta, turn):
        if meta["status"] in FINISHED:
            raise problem(409, "This case is closed. Start a new one.", "game_over")
        if meta["status"] == "confirming" and turn["action"] != "confirm":
            raise problem(409, "Answer the question first: are you sure?", "confirm_first")
        if meta["status"] != "confirming" and turn["action"] == "confirm":
            raise problem(409, "There is no accusation to confirm.", "nothing_to_confirm")
        action = turn["action"]
        if action in ("ask", "files"):
            values, _ = self.snapshot(meta["game_id"])
            if not guard.within_budget(values.get("steps_used", 0), values.get("tokens_used", 0)):
                logs.log_event("WARNING", "budget_exceeded", game=GAME, game_id=meta["game_id"],
                               steps_used=values.get("steps_used", 0), tokens_used=values.get("tokens_used", 0))
                raise problem(409, guard.BUDGET_MESSAGE, "budget_exceeded")
        if action == "ask":
            if turn.get("suspect") not in case.SUSPECTS:
                raise problem(400, "Pick one of the suspects.", "bad_suspect")
            if meta["questions_used"] >= case.MAX_QUESTIONS:
                raise problem(409, "You have no questions left. Search, read the files or accuse.", "no_questions")
            turn["question"] = clean_text(turn.get("question"))
        elif action == "search":
            if turn.get("room") not in case.ROOMS:
                raise problem(400, "Pick one of the rooms.", "bad_room")
        elif action == "files":
            turn["query"] = clean_text(turn.get("query"))
        elif action == "present":
            if turn.get("statement") not in case.STATEMENTS:
                raise problem(400, "Pick one of the recorded statements.", "bad_statement")
            values, _ = self.snapshot(meta["game_id"])
            if turn.get("clue") not in case.CLUES or turn["clue"] not in values.get("clues", []):
                raise problem(400, "Pick a clue you have found.", "bad_clue")
        elif action == "accuse":
            if turn.get("suspect") not in case.SUSPECTS or turn.get("weapon") not in case.WEAPONS:
                raise problem(400, "Pick a suspect and a weapon.", "bad_accusation")
            values, _ = self.snapshot(meta["game_id"])
            if f"{turn['suspect']}:{turn['weapon']}" in values.get("accused", []):
                raise problem(409, "You already made that accusation and it was wrong. Pin something else.",
                              "already_accused")
        return turn

    def graph_input(self, turn):
        if turn["action"] == "confirm":
            return Command(resume=bool(turn.get("confirmed")))
        return {"turn": turn}

    def after_turn(self, game_id, meta):
        values, pending = self.snapshot(game_id)
        status = "confirming" if pending else values.get("status", "active")
        self.save_meta(game_id, status=status, questions_used=values.get("questions_used", 0))
        if status in FINISHED:
            logs.log_event("INFO", "game_finished", game=GAME, game_id=game_id, outcome=status,
                           questions_used=values.get("questions_used", 0), steps_used=values.get("steps_used", 0),
                           tokens_used=values.get("tokens_used", 0))
            self.push_result(self.meta(game_id))

    def act(self, game_id, player_id, turn):
        meta = self.owned(game_id, player_id)
        with self.game_lock(game_id):
            meta = self.meta(game_id)
            turn = self.check_turn(meta, dict(turn))
            try:
                self.graph.invoke(self.graph_input(turn), self.config(game_id))
            except llm.ModelFailed:
                raise problem(503, "The house falls silent for a moment. Try again.", "model_unavailable")
            self.after_turn(game_id, meta)
        return self.view(game_id, player_id)

    def stream_ask(self, game_id, player_id, turn):
        meta = self.owned(game_id, player_id)
        lock = self.game_lock(game_id)
        lock.acquire()
        try:
            meta = self.meta(game_id)
            turn = self.check_turn(meta, dict(turn, action="ask"))
        except Exception:
            lock.release()
            raise

        def events():
            try:
                for mode, chunk in self.graph.stream({"turn": turn}, self.config(game_id),
                                                     stream_mode=["custom", "values"]):
                    if mode == "custom" and "token" in chunk:
                        yield sse({"type": "token", "text": chunk["token"]})
                self.after_turn(game_id, meta)
                yield sse({"type": "done", "game": self.view(game_id, player_id)})
            except llm.ModelFailed:
                yield sse({"type": "error", "message": "The house falls silent for a moment. Try again.",
                           "code": "model_unavailable"})
            finally:
                lock.release()

        return events()

    def push_result(self, meta):
        values, _ = self.snapshot(meta["game_id"])
        won = meta["status"] == "won"
        sent = report_result(GAME, meta["player_id"], meta["game_id"], meta["status"],
                             100 if won else 0, values.get("questions_used", meta["questions_used"]))
        if sent:
            self.save_meta(meta["game_id"], result_reported=1)
        return sent

    def purge(self, player_id):
        with self.lock:
            ids = [row[0] for row in self.connection.execute(
                "SELECT game_id FROM mystery_games WHERE player_id = ?", (player_id,))]
            for game_id in ids:
                self.saver.delete_thread(game_id)
            self.connection.execute("DELETE FROM mystery_games WHERE player_id = ?", (player_id,))
            self.connection.commit()
        return len(ids)


def sse(data):
    return f"data: {json.dumps(data)}\n\n"
