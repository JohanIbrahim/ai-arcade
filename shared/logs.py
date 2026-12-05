"""Structured logs: one JSON object per line, the same request_id in every service.

Never logged: passwords, tokens, keys, secrets, cookies, the secret answer, full prompts.
Full prompts belong in the trace tool (shared/tracing.py), not here.
"""
import json
import logging
import os
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

import recorder
from arcade import setting

NEVER_LOG = {"password", "password_again", "current_password", "new_password", "token", "refresh_token",
             "access_token", "api_key", "llm_api_key", "secret", "internal_secret", "jwt_secret", "authorization",
             "cookie", "set-cookie", "canary", "answer_key"}
SECRET_SETTINGS = ("INTERNAL_SECRET", "JWT_SECRET", "LLM_API_KEY", "SMTP_PASSWORD")
MAX_FIELD_LENGTH = 300
LEVELS = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "WARN": 30, "ERROR": 40, "CRITICAL": 50}
RETENTION_DAYS = 7
REDACTED = "[REDACTED]"

_service = {"name": None}
_handlers = {"key": None, "logger": None}
_lock = threading.Lock()


def set_service(name):
    """Default service name for this process; SERVICE_NAME in the environment wins."""
    _service["name"] = name


def service_name():
    return setting("SERVICE_NAME", "") or _service["name"] or "arcade"


def new_request_id():
    return "req_" + uuid.uuid4().hex[:12]


def _normal(key):
    return str(key).strip().lower().replace("-", "_")


NEVER_NORMAL = {_normal(word) for word in NEVER_LOG}


def secret_key(key):
    name = _normal(key)
    for word in NEVER_NORMAL:
        if name == word or name.startswith(word + "_") or name.endswith("_" + word) or f"_{word}_" in name:
            return True
    return False


def _secret_values():
    values = []
    for name in SECRET_SETTINGS:
        value = os.environ.get(name, "")
        if len(value) >= 8:
            values.append(value)
    return values


def _clean_text(value, secrets):
    text = str(value)
    for secret in secrets:
        if secret in text:
            text = text.replace(secret, REDACTED)
    text = text.replace("\r", " ").replace("\n", " ")
    if len(text) > MAX_FIELD_LENGTH:
        text = text[:MAX_FIELD_LENGTH] + "...[cut]"
    return text


def clean_fields(fields, _secrets=None):
    secrets = _secret_values() if _secrets is None else _secrets
    if isinstance(fields, dict):
        return {str(key): (REDACTED if secret_key(key) else clean_fields(value, secrets))
                for key, value in fields.items()}
    if isinstance(fields, (list, tuple, set)):
        return [clean_fields(value, secrets) for value in list(fields)[:50]]
    if fields is None or isinstance(fields, (bool, int, float)):
        return fields
    return _clean_text(fields, secrets)


def _logger():
    log_dir = setting("LOG_DIR", "")
    name = service_name()
    key = (log_dir, name)
    with _lock:
        if _handlers["key"] == key and _handlers["logger"] is not None:
            return _handlers["logger"]
        logger = logging.getLogger(f"arcade.events.{name}")
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()
        logger.setLevel(logging.DEBUG)
        logger.propagate = False
        stream = logging.StreamHandler(sys.stdout)
        stream.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(stream)
        if log_dir:
            folder = Path(log_dir)
            folder.mkdir(parents=True, exist_ok=True)
            handler = TimedRotatingFileHandler(folder / f"{name}.jsonl", when="midnight", backupCount=RETENTION_DAYS,
                                               encoding="utf-8", utc=True, delay=True)
            handler.setFormatter(logging.Formatter("%(message)s"))
            logger.addHandler(handler)
        _handlers.update(key=key, logger=logger)
        return logger


def reset():
    """Close file handlers (tests, and before a log folder is removed)."""
    with _lock:
        logger = _handlers["logger"]
        if logger is not None:
            for handler in list(logger.handlers):
                logger.removeHandler(handler)
                handler.close()
        _handlers.update(key=None, logger=None)


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def log_event(level, event, request_id=None, **fields):
    level = str(level).upper()
    threshold = LEVELS.get(setting("LOG_LEVEL", "INFO").upper(), 20)
    if LEVELS.get(level, 20) < threshold:
        return None
    if request_id is None:
        request_id = recorder.current_request_id.get()
    if "player_id" not in fields and recorder.current_player.get():
        fields["player_id"] = recorder.current_player.get()
    line = {"time": now_iso(), "service": service_name(), "level": level, "event": str(event),
            "request_id": request_id}
    for key, value in clean_fields(fields).items():
        if key not in line:
            line[key] = value
    text = json.dumps(line, ensure_ascii=True, default=str)
    try:
        _logger().log(LEVELS.get(level, 20), text)
    except Exception:
        pass
    return line


def price(input_tokens, output_tokens):
    try:
        per_in = float(setting("PRICE_INPUT_PER_M", "0") or 0)
        per_out = float(setting("PRICE_OUTPUT_PER_M", "0") or 0)
    except ValueError:
        per_in = per_out = 0.0
    return round(input_tokens * per_in / 1_000_000 + output_tokens * per_out / 1_000_000, 8)


def log_model_call(entry):
    """Write the model_call line for one recorder entry."""
    # Usage the provider did not return stays unknown (null), never 0, and so does its cost.
    tokens_in, tokens_out = entry.get("input_tokens"), entry.get("output_tokens")
    known = tokens_in is not None and tokens_out is not None
    level = "INFO" if entry.get("outcome") == "ok" else "ERROR"
    return log_event(level, "model_call", entry.get("request_id"), game=entry.get("game"), step=entry.get("step"),
                     model=entry.get("model"), input_tokens=int(tokens_in) if tokens_in is not None else None,
                     output_tokens=int(tokens_out) if tokens_out is not None else None,
                     latency_ms=int(round(float(entry.get("seconds") or 0) * 1000)),
                     cost_usd=price(int(tokens_in), int(tokens_out)) if known else None, outcome=entry.get("outcome"),
                     retries=entry.get("retries", 0), run=entry.get("run"), player_id=entry.get("player_id"))


def outcome_of(error):
    if isinstance(error, TimeoutError) or "timeout" in type(error).__name__.lower():
        return "timeout"
    return "error"


def usage_from(result):
    if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], dict) and "input_tokens" in result[1]:
        return result[1]
    return None


def timed_model_call(game, step, request_id, call, input_tokens=0, output_tokens=0, model="", retries=0):
    """Time call(), record it (for report.py) and write one model_call log line. Re-raises errors."""
    started = time.time()
    try:
        result = call()
    except Exception as error:
        entry = recorder.record(game, step, started, input_tokens, output_tokens, model, outcome=outcome_of(error),
                                retries=retries, request_id=request_id, notify=False)
        log_model_call(entry)
        raise
    usage = usage_from(result) or {}
    entry = recorder.record(game, step, started, int(usage.get("input_tokens", input_tokens)),
                            int(usage.get("output_tokens", output_tokens)), model, retries=retries,
                            request_id=request_id, notify=False)
    log_model_call(entry)
    return result


recorder.add_listener(log_model_call)
