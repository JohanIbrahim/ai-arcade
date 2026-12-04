"""The AI harness shared by all three games.

The model writes words; this module is the fence around it. It cleans what the player
types, checks what the model sends back, stops runaway games and slow calls.
"""
import concurrent.futures
import contextvars
import json
import re

from pydantic import BaseModel, ValidationError

MAX_INPUT = 200
CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
MAX_STEPS = 12
MAX_TOKENS_PER_GAME = 20000
MODEL_TIMEOUT_SECONDS = 30
SAFE_FALLBACKS = {"mystery": "unclear", "kitchen": None, "quiz": None}
MAX_TEXT_REPLY = 2000
BUDGET_MESSAGE = "This game has used its model budget. Finish it without the AI or start a new one."


class BudgetExceeded(RuntimeError):
    """Raised before a model call that would go over MAX_STEPS or MAX_TOKENS_PER_GAME."""


class ModelTimeout(TimeoutError):
    """Raised when one model call takes longer than MODEL_TIMEOUT_SECONDS."""


def clean_input(text, limit=MAX_INPUT):
    cleaned = CONTROL_CHARACTERS.sub("", str(text if text is not None else ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()[:limit].strip()
    if not cleaned:
        raise ValueError("Input is empty after cleaning.")
    return cleaned


def _parse(reply):
    if isinstance(reply, BaseModel):
        return reply.model_dump()
    if isinstance(reply, (bytes, bytearray)):
        reply = reply.decode("utf-8", "replace")
    if isinstance(reply, str):
        text = reply.strip()
        if text.startswith("```"):
            text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text)
        return json.loads(text)
    return reply


def validate(reply, shape, game):
    """Return reply checked against shape, or the game's safe fallback. Never raises."""
    fallback = SAFE_FALLBACKS.get(game)
    if shape is str:
        text = CONTROL_CHARACTERS.sub("", reply).strip() if isinstance(reply, str) else ""
        return text[:MAX_TEXT_REPLY] if text else fallback
    try:
        if isinstance(reply, shape):
            return reply
        return shape.model_validate(_parse(reply))
    except (ValidationError, ValueError, TypeError, AttributeError):
        return fallback


def within_budget(steps, tokens):
    return steps < MAX_STEPS and tokens < MAX_TOKENS_PER_GAME


def require_budget(steps, tokens):
    if not within_budget(steps, tokens):
        raise BudgetExceeded(f"steps={steps} tokens={tokens}")


def never_in(prompt, secrets):
    lowered = str(prompt).lower()
    for secret in secrets:
        if secret and str(secret).lower() in lowered:
            raise AssertionError("A secret appears in the prompt.")
    return True


def with_timeout(call, seconds=MODEL_TIMEOUT_SECONDS):
    """Run call() in a worker thread (keeping context variables) and give up after seconds."""
    context = contextvars.copy_context()
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    future = pool.submit(context.run, call)
    try:
        return future.result(timeout=seconds)
    except concurrent.futures.TimeoutError as error:
        raise ModelTimeout(f"model call took longer than {seconds}s") from error
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def checked(call, shape, game, tries=2):
    """Call the model, validate, try once more, then return the safe fallback."""
    fallback = SAFE_FALLBACKS.get(game)
    for _ in range(tries):
        result = validate(call(), shape, game)
        if result is not fallback and result != fallback:
            return result
    return fallback
