"""Timed kitchen rounds (Decision 126).

A round owns one theme (from rules.THEMES), the latest validated basket and a server-side 60-second ingredient
timer. The timer starts only when the page says the scene and its controls are ready (POST ready), so loading
and cooking time are never counted. The basket is saved with plain code (no model call) while the timer runs.
The round is submitted exactly once: by the player at the counter, or by the server at the deadline (a timer
thread, and again lazily on the next read in case that thread never ran). An empty basket at the deadline ends
the round with an explanation and nothing is cooked. Refreshing or reconnecting reads the same round: the timer
never restarts and a second order is never created.
"""
import json
import random
import threading
import time
import uuid

from fastapi import HTTPException

import logs
import rules

OPEN = ("waiting", "selecting")
clock = time.time


def problem(status, message, code):
    return HTTPException(status, {"message": message, "code": code})


class Rounds:
    def __init__(self, jobs, rng=None):
        self.jobs = jobs
        self.connection = jobs.connection
        self.lock = jobs.lock
        self.rng = rng or random.Random()
        self.timers = {}
        with self.lock:
            self.connection.execute(
                "CREATE TABLE IF NOT EXISTS kitchen_rounds (round_id TEXT PRIMARY KEY, player_id TEXT NOT NULL, "
                "theme TEXT NOT NULL, status TEXT NOT NULL, basket TEXT NOT NULL, allergies TEXT NOT NULL, "
                "servings INTEGER NOT NULL, ready_at REAL, deadline REAL, job_id TEXT, reason TEXT, "
                "submitted_by TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL)")
            self.connection.execute("CREATE INDEX IF NOT EXISTS kitchen_rounds_player ON kitchen_rounds(player_id)")
            self.connection.commit()

    def close(self):
        for timer in self.timers.values():
            timer.cancel()
        self.timers.clear()

    # ---- storage ----
    KEYS = ("round_id", "player_id", "theme", "status", "basket", "allergies", "servings", "ready_at", "deadline",
            "job_id", "reason", "submitted_by")

    def row(self, round_id):
        with self.lock:
            found = self.connection.execute(f"SELECT {', '.join(self.KEYS)} FROM kitchen_rounds WHERE round_id = ?",
                                            (round_id,)).fetchone()
        if found is None:
            return None
        data = dict(zip(self.KEYS, found))
        data["basket"] = json.loads(data["basket"])
        data["allergies"] = json.loads(data["allergies"])
        return data

    def save(self, round_id, **fields):
        for name in ("basket", "allergies"):
            if name in fields:
                fields[name] = json.dumps(fields[name])
        fields["updated_at"] = clock()
        names = ", ".join(f"{name} = ?" for name in fields)
        with self.lock:
            self.connection.execute(f"UPDATE kitchen_rounds SET {names} WHERE round_id = ?",
                                    (*fields.values(), round_id))
            self.connection.commit()

    def owned(self, round_id, player_id):
        row = self.row(round_id)
        if row is None or row["player_id"] != player_id:
            raise problem(404, "No such round.", "not_found")
        return row

    # ---- the round ----
    def new(self, player_id):
        """A new round, or the player's round that is still open (a refresh never makes a second one)."""
        with self.lock:
            open_ids = [round_id for (round_id,) in self.connection.execute(
                "SELECT round_id FROM kitchen_rounds WHERE player_id = ? AND status IN ('waiting', 'selecting') "
                "ORDER BY created_at DESC", (player_id,)).fetchall()]
        for round_id in open_ids:  # settled outside the lock: settling may start cooking
            row = self.settle(self.row(round_id))
            if row["status"] in OPEN:
                return self.view(row)
        with self.lock:
            if self.jobs.busy(player_id):
                raise problem(409, "Your last dish is still cooking. Wait for it to finish.", "job_in_progress")
            round_id = uuid.uuid4().hex
            now = clock()
            self.connection.execute(
                "INSERT INTO kitchen_rounds (round_id, player_id, theme, status, basket, allergies, servings, "
                "created_at, updated_at) VALUES (?, ?, ?, 'waiting', '[]', '[]', 2, ?, ?)",
                (round_id, player_id, self.rng.choice(rules.THEMES), now, now))
            self.connection.commit()
        return self.view(self.row(round_id))

    def get(self, round_id, player_id):
        return self.view(self.settle(self.owned(round_id, player_id)))

    def ready(self, round_id, player_id):
        """The scene and controls are ready: start the timer once. Calling it again changes nothing."""
        self.settle(self.owned(round_id, player_id))
        with self.lock:
            row = self.row(round_id)
            if row["status"] == "waiting":
                now = clock()
                self.save(round_id, status="selecting", ready_at=now, deadline=now + rules.SELECT_SECONDS)
                self.arm(round_id, rules.SELECT_SECONDS)
                row = self.row(round_id)
        return self.view(row)

    def basket(self, round_id, player_id, ingredients, allergies, servings):
        """Save the latest validated basket (plain code, no model call). Refused once the timer has run out."""
        self.settle(self.owned(round_id, player_id))
        basket = rules.clean_basket(ingredients)
        with self.lock:
            row = self.row(round_id)
            if row["status"] not in OPEN:
                raise problem(409, "Time is up: the basket is locked.", "round_closed")
            self.save(round_id, basket=basket, allergies=rules.clean_allergies(allergies),
                      servings=max(1, min(rules.MAX_SERVINGS, int(servings or 2))))
        return self.view(self.row(round_id))

    def submit(self, round_id, player_id):
        """Send the basket to the kitchen early. Idempotent: a second submit returns the same order."""
        row = self.settle(self.owned(round_id, player_id))
        if row["status"] == "waiting":
            raise problem(409, "The round has not started yet.", "round_not_started")
        if row["status"] == "selecting":
            row = self.lock_and_submit(row, "player")
        return self.view(row)

    def settle(self, row):
        """Past the deadline and still open: lock the basket and submit it (once)."""
        if row and row["status"] == "selecting" and row["deadline"] is not None and clock() >= row["deadline"]:
            return self.lock_and_submit(row, "timer")
        return row

    def lock_and_submit(self, row, by):
        with self.lock:
            row = self.row(row["round_id"])  # re-read inside the lock: only the first caller submits
            if row["status"] != "selecting":
                return row
            timer = self.timers.pop(row["round_id"], None)
            if timer:
                timer.cancel()
            if not row["basket"]:
                self.save(row["round_id"], status="empty", submitted_by=by,
                          reason="The basket was empty when the time ran out, so nothing could be cooked. "
                                 "Start a new round and pick at least one ingredient.")
                logs.log_event("INFO", "round_empty", game="kitchen", game_id=row["round_id"])
                return self.row(row["round_id"])
            # Locked before cooking starts, so a second caller (timer, refresh, double click) sees 'submitted'.
            self.save(row["round_id"], status="submitted", submitted_by=by)
        # Cooking starts outside the lock (the crew reports progress from its own thread through the same lock).
        try:
            started = self.jobs.start(row["player_id"], row["basket"], row["allergies"], row["servings"],
                                      row["theme"])
        except rules.BadOrder as error:
            self.save(row["round_id"], status="empty", reason=f"{error} Start a new round and try again.")
            return self.row(row["round_id"])
        except HTTPException as error:
            detail = error.detail if isinstance(error.detail, dict) else {}
            self.save(row["round_id"], status="empty",
                      reason=detail.get("message", "The kitchen could not take the order.") +
                      " Start a new round and try again.")
            return self.row(row["round_id"])
        self.save(row["round_id"], job_id=started["id"])
        logs.log_event("INFO", "round_submitted", game="kitchen", game_id=row["round_id"], by=by)
        return self.row(row["round_id"])

    def arm(self, round_id, seconds):
        """Submit at the deadline even if nobody is looking (a lazy settle on the next read covers a lost timer)."""
        if self.jobs.inline:
            return
        timer = threading.Timer(seconds + 0.05, self.on_timer, args=(round_id,))
        timer.daemon = True
        self.timers[round_id] = timer
        timer.start()

    def on_timer(self, round_id):
        try:
            self.settle(self.row(round_id))
        except Exception as error:  # a background timer must never crash the service
            logs.log_event("ERROR", "round_timer_failed", game="kitchen", game_id=round_id,
                           error=type(error).__name__)

    def view(self, row):
        seconds_left = None
        if row["status"] == "selecting" and row["deadline"] is not None:
            seconds_left = max(0.0, round(row["deadline"] - clock(), 2))
        order = None
        if row["job_id"]:
            order = self.jobs.view(row["job_id"], row["player_id"])
        return {"id": row["round_id"], "theme": row["theme"], "status": row["status"], "basket": row["basket"],
                "allergies": row["allergies"], "servings": row["servings"], "seconds_left": seconds_left,
                "select_seconds": rules.SELECT_SECONDS, "urgent_seconds": rules.URGENT_SECONDS,
                "started": row["ready_at"] is not None, "submitted_by": row["submitted_by"], "reason": row["reason"],
                "order_id": row["job_id"], "order": order}

    def purge(self, player_id):
        with self.lock:
            count = self.connection.execute("DELETE FROM kitchen_rounds WHERE player_id = ?", (player_id,)).rowcount
            self.connection.commit()
        return count
