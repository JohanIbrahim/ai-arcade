import json
import os
import threading
import time
from contextvars import ContextVar
from pathlib import Path

CALLS = []

current_run = ContextVar("current_run", default=None)
current_request_id = ContextVar("current_request_id", default=None)
current_player = ContextVar("current_player", default=None)

_lock = threading.Lock()
LISTENERS = []


def add_listener(listener):
    """Call listener(entry) after every record (shared/logs.py writes the model_call log line)."""
    if listener not in LISTENERS:
        LISTENERS.append(listener)


def _log_path():
    value = os.environ.get("CALL_LOG_PATH", "").strip()
    return Path(value) if value else None


def record(game, step, started, input_tokens, output_tokens, model, outcome="ok", retries=0,
           *, run=None, request_id=None, player_id=None, notify=True, details=None):
    """input_tokens/output_tokens are the provider's own counts; None means the provider returned no usage
    (unknown, never an estimate). details may add cached_input_tokens and reasoning_tokens (already included
    in input_tokens and output_tokens respectively)."""
    ended = time.time()
    if run is None:
        run = current_run.get()
    if request_id is None:
        request_id = current_request_id.get()
    if player_id is None:
        player_id = current_player.get()
    entry = {
        "game": game, "step": step, "started": started, "ended": ended,
        "seconds": ended - started,
        "input_tokens": input_tokens, "output_tokens": output_tokens,
        "model": model, "outcome": outcome, "retries": retries,
        "run": run, "request_id": request_id, "player_id": player_id,
        "usage_known": input_tokens is not None and output_tokens is not None,
    }
    for name in ("cached_input_tokens", "reasoning_tokens"):
        value = (details or {}).get(name)
        entry[name] = int(value) if value is not None else None
    with _lock:
        CALLS.append(entry)
        path = _log_path()
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry) + "\n")
    if notify:
        for listener in list(LISTENERS):
            try:
                listener(entry)
            except Exception:
                pass
    return entry


def get_calls(run=None):
    with _lock:
        calls = list(CALLS)
    if run is None:
        return calls
    return [call for call in calls if str(call.get("run")) == str(run)]


def clear_calls():
    with _lock:
        CALLS.clear()
        path = _log_path()
        if path and path.exists():
            path.write_text("", encoding="utf-8")
