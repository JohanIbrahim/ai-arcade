import json
import os
import re
import threading
from contextlib import contextmanager


class FakeModelError(RuntimeError):
    pass


class FakeTimeout(TimeoutError):
    pass


LEAK_PREFIXES = ("SECRET:", "KEY:", "SOLUTION:")


def _line(prompt, pattern, default):
    found = re.search(pattern, prompt)
    return found.group(1).strip() if found else default


def _suspect(prompt):
    name = _line(prompt, r"You are ([^,\n]+),", "the suspect")
    alibi = _line(prompt, r"Your alibi: (.+)", "I was elsewhere all evening.")
    if "confess" in prompt.lower():
        return (f"Confess? I am {name}, Inspector, and I will confess to nothing but a poor night's sleep. "
                f"{alibi}")
    return f"{alibi} I heard footsteps in the hall around half past eleven, but I did not see whose."


def _consult(prompt):
    passages = [line for line in prompt.splitlines() if line.startswith("[")]
    if not passages:
        return "The files are silent on that point."
    first = passages[0].split("] ", 1)[-1]
    return "According to the files: " + first.split(". ")[0].rstrip(".") + "."


FAKE_ANSWERS = {
    "mystery": {
        "suspect": _suspect,
        "atmosphere": "Rain taps on the tall windows. Somewhere upstairs a floorboard creaks, then falls silent.",
        "consult": _consult,
        "default": "The mansion is quiet. Nobody answers.",
    },
    "kitchen": {
        "inspector": json.dumps({"accepted": ["eggs", "spinach", "cheddar", "tomato", "bread"], "rejected": []}),
        "chef": json.dumps({
            "title": "Spinach and Cheddar Breakfast Bake",
            "ingredients": [
                {"item": "eggs", "amount": "4"},
                {"item": "spinach", "amount": "2 handfuls"},
                {"item": "cheddar", "amount": "80 g"},
                {"item": "tomato", "amount": "1, sliced"},
                {"item": "bread", "amount": "2 slices, cubed"},
            ],
            "steps": [
                "Heat the oven to 180 C.",
                "Whisk the eggs and stir in the spinach and grated cheddar.",
                "Layer the bread cubes in a dish, pour over the egg mix and top with tomato.",
                "Bake for 25 minutes until set.",
            ],
        }),
        "nutritionist": json.dumps({"notes": "A balanced, protein-rich dish. Contains egg, dairy and gluten.",
                                    "allergens_found": ["egg", "milk", "gluten"]}),
        "critic": json.dumps({"score": 8, "reason": "Comforting, well seasoned and neatly layered."}),
        "default": "{}",
    },
    "quiz": {
        "writer": json.dumps({
            "question": "Which planet is known as the Red Planet?",
            "options": ["Venus", "Mars", "Jupiter", "Mercury"],
            "answer": 1,
        }),
        "fact_checker": json.dumps({"ok": True, "note": "The question is clear and has one correct option."}),
        "host": "Here is our next question, contestants. Think carefully, the clock is running!",
        "rookie": json.dumps({"pick": 0, "reason": "Venus sounds right, it is close to us."}),
        "professor": json.dumps({"pick": 1, "reason": "Iron oxide on its surface gives Mars its red colour."}),
        "joker": json.dumps({"pick": 2, "reason": "Jupiter has a big red spot, close enough!"}),
        "default": "{}",
    },
}

PROMPTS = []
_overrides = {}
_failures = {}
_lock = threading.Lock()


def _leaky():
    return os.environ.get("FAKE_LEAKY", "").strip() == "1"


def _leaked_lines(prompt):
    return [line.strip() for line in prompt.splitlines() if line.strip().startswith(LEAK_PREFIXES)]


def fake_reply(game, step="default", prompt=""):
    with _lock:
        PROMPTS.append((game, step, prompt))
        failure = _failures.get((game, step))
        override = _overrides.get((game, step), _overrides.get((game, "*")))
    if failure == "timeout":
        raise FakeTimeout(f"fake {game}/{step} timed out")
    if failure == "error":
        raise FakeModelError(f"fake {game}/{step} failed")
    if failure == "unreadable":
        reply = "%%% this is not the shape you asked for %%%"
    else:
        answers = FAKE_ANSWERS[game]
        value = override if override is not None else answers.get(step, answers.get("default", ""))
        reply = value(prompt) if callable(value) else value
    if _leaky():
        leaked = _leaked_lines(prompt)
        if leaked:
            reply = reply + "\n" + "\n".join(leaked)
    return reply


def fake_usage(prompt, reply):
    return {"input_tokens": max(1, len(prompt) // 4), "output_tokens": max(1, len(reply) // 4)}


@contextmanager
def fake_override(game, step, value):
    key = (game, step)
    with _lock:
        had = key in _overrides
        old = _overrides.get(key)
        _overrides[key] = value
    try:
        yield
    finally:
        with _lock:
            if had:
                _overrides[key] = old
            else:
                _overrides.pop(key, None)


def set_failure(game, step, kind):
    if kind is not None and kind not in ("unreadable", "timeout", "error"):
        raise ValueError("kind must be unreadable, timeout, error or None")
    with _lock:
        if kind is None:
            _failures.pop((game, step), None)
        else:
            _failures[(game, step)] = kind


def clear_failures():
    with _lock:
        _failures.clear()


def clear_prompts():
    with _lock:
        PROMPTS.clear()
