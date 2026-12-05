import contextvars
import json
import logging
import sqlite3
import threading
import time
import uuid

from fastapi import HTTPException

import flow
import guard
import logs
import rules
from arcade import game_db_path, report_result

GAME = "kitchen"
RUNNING = ("queued", "running")
log = logging.getLogger("kitchen.jobs")


def problem(status, message, code):
    return HTTPException(status, {"message": message, "code": code})


class Jobs:
    def __init__(self, path=None, inline=False):
        self.path = str(path or game_db_path(GAME))
        self.inline = inline
        self.connection = sqlite3.connect(self.path, check_same_thread=False)
        self.lock = threading.RLock()
        self.threads = {}
        with self.lock:
            self.connection.execute(
                "CREATE TABLE IF NOT EXISTS kitchen_jobs (job_id TEXT PRIMARY KEY, player_id TEXT NOT NULL, "
                "status TEXT NOT NULL, stage TEXT NOT NULL, request TEXT NOT NULL, result TEXT, "
                "result_reported INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL, updated_at REAL NOT NULL)")
            self.connection.execute("CREATE INDEX IF NOT EXISTS kitchen_jobs_player ON kitchen_jobs(player_id)")
            self.connection.execute("UPDATE kitchen_jobs SET status = 'failed', stage = 'failed', updated_at = ? "
                                    "WHERE status IN ('queued', 'running')", (time.time(),))
            self.connection.commit()

    def close(self):
        self.connection.close()

    def row(self, job_id):
        with self.lock:
            found = self.connection.execute(
                "SELECT job_id, player_id, status, stage, request, result, result_reported FROM kitchen_jobs "
                "WHERE job_id = ?", (job_id,)).fetchone()
        if found is None:
            return None
        keys = ("job_id", "player_id", "status", "stage", "request", "result", "result_reported")
        data = dict(zip(keys, found))
        data["request"] = json.loads(data["request"])
        data["result"] = json.loads(data["result"]) if data["result"] else None
        return data

    def save(self, job_id, **fields):
        for name in ("request", "result"):
            if name in fields and not isinstance(fields[name], str):
                fields[name] = json.dumps(fields[name])
        fields["updated_at"] = time.time()
        names = ", ".join(f"{name} = ?" for name in fields)
        with self.lock:
            self.connection.execute(f"UPDATE kitchen_jobs SET {names} WHERE job_id = ?", (*fields.values(), job_id))
            self.connection.commit()

    def busy(self, player_id):
        with self.lock:
            return self.connection.execute(
                "SELECT job_id FROM kitchen_jobs WHERE player_id = ? AND status IN ('queued', 'running')",
                (player_id,)).fetchone() is not None

    def start(self, player_id, ingredients, allergies, servings, theme=""):
        ingredients = rules.clean_ingredients(ingredients)
        allergies = rules.clean_allergies(allergies)
        servings = max(1, min(rules.MAX_SERVINGS, int(servings or 2)))
        job_id = uuid.uuid4().hex
        request = {"ingredients": ingredients, "allergies": allergies, "servings": servings}
        if theme in rules.THEMES:
            request["theme"] = theme
        with self.lock:
            if self.busy(player_id):
                raise problem(409, "Your last dish is still cooking. Wait for it to finish.", "job_in_progress")
            now = time.time()
            self.connection.execute(
                "INSERT INTO kitchen_jobs (job_id, player_id, status, stage, request, created_at, updated_at) "
                "VALUES (?, ?, 'queued', 'queued', ?, ?, ?)", (job_id, player_id, json.dumps(request), now, now))
            self.connection.commit()
        context = contextvars.copy_context()
        if self.inline:
            context.run(self.cook, job_id, player_id, request)
        else:
            thread = threading.Thread(target=context.run, args=(self.cook, job_id, player_id, request), daemon=True)
            self.threads[job_id] = thread
            thread.start()
        return {"id": job_id, "status": self.row(job_id)["status"]}

    def cook(self, job_id, player_id, request):
        self.save(job_id, status="running", stage="inspecting")

        def progress(stage, state):
            self.save(job_id, stage=stage, result=summary(state))

        try:
            state = flow.run_order(request["ingredients"], request["allergies"], request["servings"], progress,
                                   request.get("theme", ""))
        except guard.BudgetExceeded:
            log.warning("kitchen job stopped: budget_exceeded")
            logs.log_event("WARNING", "budget_exceeded", game=GAME, game_id=job_id, outcome="rejected")
            self.save(job_id, status="failed", stage="failed",
                      result={"reason": guard.BUDGET_MESSAGE, "code": "budget_exceeded"})
            return
        except Exception as error:
            if isinstance(error.__cause__ or error.__context__, guard.BudgetExceeded):
                logs.log_event("WARNING", "budget_exceeded", game=GAME, game_id=job_id, outcome="rejected")
                self.save(job_id, status="failed", stage="failed",
                          result={"reason": guard.BUDGET_MESSAGE, "code": "budget_exceeded"})
                return
            log.warning("kitchen job failed: %s", type(error).__name__)
            logs.log_event("ERROR", "job_failed", game=GAME, game_id=job_id, error=type(error).__name__,
                           outcome="error")
            self.save(job_id, status="failed", stage="failed",
                      result={"reason": "The kitchen had a problem and nothing was served. Try again.",
                              "code": "model_unavailable"})
            return
        result = summary(state)
        status = "served" if state.outcome == "served" else "refused"
        self.save(job_id, status=status, stage="done", result=result)
        logs.log_event("INFO", "job_finished", game=GAME, game_id=job_id, outcome=status, attempts=state.attempt)
        self.push_result(self.row(job_id))

    def wait(self, job_id, seconds=60):
        thread = self.threads.get(job_id)
        if thread:
            thread.join(seconds)

    def view(self, job_id, player_id):
        row = self.row(job_id)
        if row is None or row["player_id"] != player_id:
            raise problem(404, "No such order.", "not_found")
        if row["status"] in ("served", "refused") and not row["result_reported"]:
            self.push_result(row)
        result = row["result"] or {}
        return {"id": row["job_id"], "status": row["status"], "stage": row["stage"],
                "request": row["request"], **result}

    def push_result(self, row):
        result = row["result"] or {}
        served = row["status"] == "served"
        score = (result.get("served") or {}).get("verdict", {}) or {}
        points = int(score.get("score", 0)) if served else 0
        redos = max(0, int(result.get("attempt", 1)) - 1)
        sent = report_result(GAME, row["player_id"], row["job_id"], row["status"], points, redos)
        if sent:
            self.save(row["job_id"], result_reported=1)
        return sent

    def purge(self, player_id):
        with self.lock:
            count = self.connection.execute("DELETE FROM kitchen_jobs WHERE player_id = ?", (player_id,)).rowcount
            self.connection.commit()
        return count


def summary(state):
    return {
        "usable": state.usable,
        "attempt": state.attempt,
        "redos": max(0, state.attempt - 1),
        "rounds": state.rounds,
        "outcome": state.outcome,
        "reason": state.reason,
        "served": state.served,
    }
