import asyncio
import json
import logging
import sqlite3
import threading
import time
import uuid

from fastapi import HTTPException
from google.adk.runners import InMemoryRunner, Runner
from google.genai import types

import guard
import logs
import rules
from arcade import game_db_path, report_result
from llm import usage_tokens
from models import Answer, FactCheck, HostLine, Question
from quiz_agents.agent import CONTESTANTS, panel, question_writer

GAME = "quiz"
APP = "quiz_showdown"
log = logging.getLogger("quiz.engine")
clock = time.time


class RoundFailed(RuntimeError):
    pass


def problem(status, message, code):
    return HTTPException(status, {"message": message, "code": code})


def question_block(public):
    lines = [public["question"]] + [f"{index}) {option}" for index, option in enumerate(public["options"])]
    return "\n".join(lines)


def new_spend():
    return {"steps": 0, "tokens": 0}


def tokens_of(event):
    """Tokens for the per-game budget only; unknown usage counts as 0 here (the recorder keeps it unknown)."""
    tokens_in, tokens_out, _ = usage_tokens(getattr(event, "usage_metadata", None))
    return (tokens_in or 0) + (tokens_out or 0)


async def run_agent(agent, state, runner=None, session_id=None, message="Begin.", spend=None):
    runner = runner or InMemoryRunner(agent=agent, app_name=APP)
    if session_id is None:
        session = await runner.session_service.create_session(app_name=APP, user_id="quiz", state=state)
        session_id = session.id
    content = types.Content(role="user", parts=[types.Part(text=message)])
    async for event in runner.run_async(user_id="quiz", session_id=session_id, new_message=content):
        if spend is not None:
            spend["tokens"] += tokens_of(event)
    final = await runner.session_service.get_session(app_name=APP, user_id="quiz", session_id=session_id)
    return dict(final.state), runner, session_id


def parse(shape, value):
    checked = guard.validate(value, shape, GAME)
    if checked is None:
        raise ValueError(f"unreadable {shape.__name__}")
    return checked


def run_bounded(agent, state, spend):
    """One agent run: budget check first, then the run with a time limit."""
    spend = spend if spend is not None else new_spend()
    guard.require_budget(spend["steps"], spend["tokens"])
    spend["steps"] += 1

    return guard.with_timeout(lambda: asyncio.run(run_agent(agent, state, spend=spend))[0],
                              guard.MODEL_TIMEOUT_SECONDS)


def write_question(topic, round_number, asked, spend=None):
    last_error = None
    for _ in range(rules.QUESTION_TRIES):
        try:
            state = run_bounded(question_writer(), {
                "topic": topic, "round": str(round_number), "asked": "; ".join(asked) or "none"}, spend)
            question = parse(Question, state.get("writer"))
            if question.question not in asked:
                return question
        except guard.BudgetExceeded:
            raise
        except Exception as error:
            last_error = error
    log.warning("question writer failed: %s", type(last_error).__name__ if last_error else "repeat")
    raise RoundFailed("writer")


def run_panel(public, include_contents="none", spend=None):
    for _ in range(2):
        try:
            state = run_bounded(panel(include_contents), {"question": question_block(public)}, spend)
            return {
                "fact_check": parse(FactCheck, state.get("fact_checker")).model_dump(),
                "host": parse(HostLine, state.get("host")).model_dump()["line"],
                "contestants": {name: parse(Answer, state.get(name)).model_dump() for name in CONTESTANTS},
            }
        except guard.BudgetExceeded:
            raise
        except Exception as error:
            log.warning("panel failed: %s", type(error).__name__)
    raise RoundFailed("panel")


async def writer_then_panel(topic, share_writer_session):
    writer_state, runner, session_id = await run_agent(question_writer(), {
        "topic": topic, "round": "1", "asked": "none"})
    public = parse(Question, writer_state["writer"]).model_dump()
    public.pop("correct")
    if share_writer_session:
        leaky = panel(include_contents="default", source_key="writer")
        shared = Runner(app_name=APP, agent=leaky, session_service=runner.session_service)
        await run_agent(leaky, None, runner=shared, session_id=session_id, message=question_block(public))
    else:
        await run_agent(panel(), {"question": question_block(public)})


class Game:
    def __init__(self, topic, players, game_id=None):
        self.game_id = game_id or uuid.uuid4().hex
        self.player_id = players
        self.topic = rules.clean_topic(topic)
        self.round = 0
        self.phase = "ready"
        self.status = "active"
        self.scores = {name: 0 for name in rules.PLAYERS}
        self.asked_at = None
        self.current_question = None
        self._answer_key = None
        self.player_choice = None
        self.answered = False
        self.late = False
        self.asked = []
        self.history = []
        self.spend = new_spend()
        self.final = None  # the wager round's state (Decision 127), saved with the game

    def to_dict(self):
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, data):
        game = cls.__new__(cls)
        game.__dict__.update(data)
        game.__dict__.setdefault("spend", new_spend())
        game.__dict__.setdefault("final", None)
        return game

    # ---- the final wager round (Decision 127) ----
    def wager_closed(self, now=None):
        final = self.final or {}
        return (now if now is not None else clock()) > final.get("deadline", 0) + rules.GRACE_SECONDS

    def all_locked(self):
        final = self.final or {}
        return bool(final.get("locked", {}).get("player")) or self.wager_closed()

    def open_wagers(self):
        """Start the wager phase; the question is not written yet. AI wagers come from code (rules.ai_wager)."""
        self.final = {
            "deadline": clock() + rules.WAGER_SECONDS,
            "previous": dict(self.scores),
            "wagers": {name: rules.ai_wager(name, self.scores) for name in CONTESTANTS},
            "locked": {name: True for name in CONTESTANTS},
            "settled": False,
        }
        self.phase = "wager"
        return self.view()

    def wager(self, player, amount):
        if player != self.player_id:
            raise problem(404, "No such game.", "not_found")
        if self.phase != "wager":
            raise problem(409, "There is no wager to place right now.", "no_wager")
        if self.final["locked"].get("player"):
            raise problem(409, "Your wager is already locked.", "wager_locked")
        if self.wager_closed():
            raise problem(409, "The wager time is over: your wager is 0.", "wager_closed")
        most = int(self.final["previous"].get("player", 0))
        if not rules.valid_wager(amount, most):
            raise problem(400, f"Wager a whole number from 0 to {most}.", "bad_wager")
        self.final["wagers"]["player"] = amount
        self.final["locked"]["player"] = True
        return self.view()

    def reveal_final(self):
        """After every wager is locked (or the deadline passed), write the final question. If writing fails the
        scores and wagers stay as saved, unsettled, so the same call can be retried safely."""
        if not self.all_locked():
            raise problem(409, "Wagers are still open.", "wager_open")
        self.final["wagers"].setdefault("player", 0)
        self.final["locked"]["player"] = True
        question = write_question(self.topic, self.round + 1, self.asked, self.spend)
        return self.present(question)

    def next_round(self):
        if self.status != "active":
            raise problem(409, "This game is finished. Start a new one.", "game_over")
        if self.phase == "asking":
            raise problem(409, "Finish this round first.", "round_open")
        if self.phase == "wager":
            return self.reveal_final()
        if self.round + 1 == rules.ROUNDS and self.final is None:
            return self.open_wagers()
        question = write_question(self.topic, self.round + 1, self.asked, self.spend)
        return self.present(question)

    def present(self, question):
        mixed = rules.shuffled(question.model_dump())
        self._answer_key = mixed.pop("correct")
        self.current_question = mixed
        self.asked.append(mixed["question"])
        self.round += 1
        self.phase = "asking"
        self.asked_at = clock()
        self.player_choice = None
        self.answered = False
        self.late = False
        return self.view()

    def answer(self, player, choice):
        if player != self.player_id:
            raise problem(404, "No such game.", "not_found")
        if self.phase != "asking":
            raise problem(409, "There is no open question.", "no_question")
        if not isinstance(choice, int) or not 0 <= choice <= 3:
            raise problem(400, "Pick one of the four options.", "bad_choice")
        if self.answered:
            raise problem(400, "You already answered this round.", "already_answered")
        self.answered = True
        if rules.in_time(self.asked_at, clock()):
            self.player_choice = choice
        else:
            self.late = True
        return self.view()

    def finish_round(self, include_contents="none"):
        if self.phase != "asking":
            raise problem(409, "There is no open question.", "no_question")
        result = run_panel(self.current_question, include_contents, self.spend)
        choices = {"player": self.player_choice}
        choices.update({name: result["contestants"][name]["choice"] for name in CONTESTANTS})
        final = self.final is not None and not self.final.get("settled") and self.round == rules.ROUNDS
        if final:  # settled once, on the server; no normal points in the final round
            self.scores = rules.settle_final(self.final["previous"], self._answer_key, choices, self.final["wagers"])
            self.final["settled"] = True
        else:
            self.scores = rules.score(self.scores, self._answer_key, choices)
        entry = {
            "round": self.round, "question": self.current_question["question"],
            "options": self.current_question["options"], "correct": self._answer_key,
            "player_choice": self.player_choice, "late": self.late,
            "contestants": result["contestants"], "host": result["host"], "fact_check": result["fact_check"],
            "scores": dict(self.scores),
        }
        if final:
            entry["wagers"] = dict(self.final["wagers"])
            entry["previous"] = dict(self.final["previous"])
        self.history.append(entry)
        logs.log_event("INFO", "round_finished", game=GAME, game_id=self.game_id, round=self.round,
                       player_correct=self.player_choice == self._answer_key, late=self.late)
        self.phase = "ready"
        self.current_question = None
        self._answer_key = None
        self.asked_at = None
        if self.round >= rules.ROUNDS:
            self.status = "finished"
        return self.view()

    def seconds_left(self):
        if self.phase != "asking" or self.asked_at is None:
            return 0
        return max(0, int(round(self.asked_at + rules.ANSWER_SECONDS - clock())))

    def wager_view(self):
        if not self.final:
            return None
        final = self.final
        reveal = self.all_locked()
        return {
            "open": self.phase == "wager" and not reveal,
            "seconds_left": max(0.0, round(final["deadline"] - clock(), 2)) if self.phase == "wager" else 0,
            "wager_seconds": rules.WAGER_SECONDS,
            "max": int(final["previous"].get("player", 0)),
            "locked": bool(final["locked"].get("player")),
            "player": final["wagers"].get("player"),
            # Bets stay hidden until every wager is locked or the deadline has passed.
            "wagers": dict(final["wagers"], player=final["wagers"].get("player", 0)) if reveal else None,
            "settled": bool(final.get("settled")),
        }

    def view(self):
        return {
            "id": self.game_id, "topic": self.topic, "round": self.round, "rounds": rules.ROUNDS,
            "phase": self.phase, "status": self.status, "scores": dict(self.scores),
            "question": dict(self.current_question) if self.current_question else None,
            "seconds_left": self.seconds_left(), "answer_seconds": rules.ANSWER_SECONDS,
            "answered": self.answered, "player_choice": self.player_choice, "late": self.late,
            "history": list(self.history),
            "final_round": self.phase == "wager" or (self.final is not None and self.round == rules.ROUNDS),
            "wager": self.wager_view(),
            "profiles": rules.PROFILES,
            "champions": rules.champions(self.scores) if self.status == "finished" else [],
            "steps_used": self.spend["steps"],
            "tokens_used": self.spend["tokens"],
        }


class Store:
    def __init__(self, path=None):
        self.path = str(path or game_db_path(GAME))
        self.connection = sqlite3.connect(self.path, check_same_thread=False)
        self.lock = threading.RLock()
        self.game_locks = {}
        with self.lock:
            self.connection.execute(
                "CREATE TABLE IF NOT EXISTS quiz_games (game_id TEXT PRIMARY KEY, player_id TEXT NOT NULL, "
                "status TEXT NOT NULL, data TEXT NOT NULL, result_reported INTEGER NOT NULL DEFAULT 0, "
                "updated_at REAL NOT NULL)")
            self.connection.execute("CREATE INDEX IF NOT EXISTS quiz_games_player ON quiz_games(player_id)")
            self.connection.commit()

    def close(self):
        self.connection.close()

    def save(self, game):
        with self.lock:
            self.connection.execute(
                "INSERT INTO quiz_games (game_id, player_id, status, data, updated_at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(game_id) DO UPDATE SET status = excluded.status, data = excluded.data, "
                "updated_at = excluded.updated_at",
                (game.game_id, game.player_id, game.status, json.dumps(game.to_dict()), time.time()))
            self.connection.commit()

    def load(self, game_id, player_id):
        with self.lock:
            row = self.connection.execute("SELECT player_id, data, result_reported FROM quiz_games "
                                          "WHERE game_id = ?", (game_id,)).fetchone()
        if row is None or row[0] != player_id:
            raise problem(404, "No such game.", "not_found")
        return Game.from_dict(json.loads(row[1])), bool(row[2])

    def lock_for(self, game_id):
        with self.lock:
            return self.game_locks.setdefault(game_id, threading.Lock())

    def new(self, player_id, topic):
        game = Game(topic, player_id)
        self.save(game)
        return game.view()

    def view(self, game_id, player_id):
        game, reported = self.load(game_id, player_id)
        if game.status == "finished" and not reported:
            self.push_result(game)
        return game.view()

    def act(self, game_id, player_id, action, *args):
        with self.lock_for(game_id):
            game, _ = self.load(game_id, player_id)
            try:
                view = getattr(game, action)(*args)
            except RoundFailed:
                self.save_spend(game)
                raise problem(503, "The quiz team is having trouble. Try that again.", "model_unavailable")
            except guard.BudgetExceeded:
                logs.log_event("WARNING", "budget_exceeded", game=GAME, game_id=game_id,
                               steps_used=game.spend["steps"], tokens_used=game.spend["tokens"])
                self.save_spend(game)
                raise problem(409, guard.BUDGET_MESSAGE, "budget_exceeded")
            self.save(game)
        if game.status == "finished":
            self.push_result(game)
        return view

    def save_spend(self, game):
        """After a failed model step keep the round untouched but remember what it cost."""
        saved, _ = self.load(game.game_id, game.player_id)
        saved.spend = game.spend
        self.save(saved)

    def push_result(self, game):
        sent = report_result(GAME, game.player_id, game.game_id, "finished", game.scores.get("player", 0),
                             len(game.history))
        if sent:
            with self.lock:
                self.connection.execute("UPDATE quiz_games SET result_reported = 1 WHERE game_id = ?",
                                        (game.game_id,))
                self.connection.commit()
        return sent

    def purge(self, player_id):
        with self.lock:
            count = self.connection.execute("DELETE FROM quiz_games WHERE player_id = ?", (player_id,)).rowcount
            self.connection.commit()
        return count
