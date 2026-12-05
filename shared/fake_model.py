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


NOT_FOOD = {"rock", "rocks", "soap", "plastic", "battery", "batteries", "shoe", "shoes", "sand", "glue",
            "paper", "bleach", "nails", "sock", "socks", "detergent", "gravel", "cardboard"}


def _listed(prompt, label):
    found = re.search(label + r": (.+)", prompt)
    return [item.strip() for item in found.group(1).split(",") if item.strip()] if found else []


def _inspector(prompt):
    items = _listed(prompt, "Items")
    usable = [item for item in items if item not in NOT_FOOD]
    return json.dumps({"usable": usable, "rejected": [item for item in items if item in NOT_FOOD]})


def _chef(prompt):
    items = _listed(prompt, "Ingredients to use") or ["rice"]
    main = items[0]
    return json.dumps({
        "title": f"Golden {main.title()} Skillet",
        "ingredients": [f"{item}, to taste" if index else f"{item}, 300 g" for index, item in enumerate(items)],
        "steps": [f"Prepare the {', '.join(items)}.",
                  "Warm a little oil in a pan and cook everything gently for 15 minutes.",
                  "Season with salt and pepper and serve hot."],
    })


def _critic(prompt):
    """A TV-judge line about an ingredient really in the dish (and the theme when there is one)."""
    found = re.search(r"Ingredients: ([^;\n]+)", prompt)
    first = found.group(1).split(",")[0].strip() if found else "the main ingredient"
    theme = re.search(r"tonight's theme, '([^']+)'", prompt)
    comment = f"Comforting, well seasoned and neatly put together: that {first} carries the plate"
    comment += f", and it is a fair nod to {theme.group(1).lower()}." if theme else "."
    return json.dumps({"score": 8, "comment": comment,
                       "improvement": "Add something fresh and sharp to lift the dish."})


QUIZ_BANK = [
    {"question": "Which planet is known as the Red Planet?", "options": ["Mars", "Venus", "Jupiter", "Mercury"]},
    {"question": "What is the capital city of Japan?", "options": ["Tokyo", "Kyoto", "Osaka", "Nagoya"]},
    {"question": "Which gas do plants take in from the air to make food?",
     "options": ["Carbon dioxide", "Oxygen", "Nitrogen", "Helium"]},
    {"question": "Who painted the Mona Lisa?",
     "options": ["Leonardo da Vinci", "Michelangelo", "Raphael", "Donatello"]},
    {"question": "How many sides does a hexagon have?", "options": ["Six", "Five", "Seven", "Eight"]},
    {"question": "Which ocean is the largest?", "options": ["Pacific", "Atlantic", "Indian", "Arctic"]},
]
QUIZ_KNOWN = {item["options"][0] for item in QUIZ_BANK}


def _writer(prompt):
    found = re.search(r"Round: (\d+)", prompt)
    number = int(found.group(1)) if found else 1
    item = QUIZ_BANK[(number - 1) % len(QUIZ_BANK)]
    return json.dumps({"question": item["question"], "options": item["options"], "correct": 0})


def _professor(prompt):
    options = re.findall(r"^([0-3])\) (.+)$", prompt, re.MULTILINE)
    for index, text in options:
        if text.strip() in QUIZ_KNOWN:
            return json.dumps({"choice": int(index), "reason": f"{text.strip()} is a well-known fact.", "confidence": 90})
    return json.dumps({"choice": 1, "reason": "A careful guess.", "confidence": 40})


FAKE_ANSWERS = {
    "mystery": {
        "suspect": _suspect,
        "atmosphere": "Rain taps on the tall windows. Somewhere upstairs a floorboard creaks, then falls silent.",
        "consult": _consult,
        "admission": lambda prompt: _line(prompt, r"Admission: (.+)", "I lied to you. I am sorry."),
        "default": "The mansion is quiet. Nobody answers.",
    },
    "kitchen": {
        "inspector": _inspector,
        "chef": _chef,
        "nutritionist": json.dumps({"calories_per_serving": 420,
                                    "tip": "Serve with a green salad to add fibre.",
                                    "allergens_found": []}),
        "critic": _critic,
        "default": "{}",
    },
    "quiz": {
        "writer": _writer,
        "fact_checker": json.dumps({"verified": True, "note": "Clear wording and exactly one correct option."}),
        "host": json.dumps({"line": "Here is our next question, contestants. Think carefully, the clock is running!"}),
        "rookie": lambda prompt: json.dumps({"choice": 0, "reason": "The first one always feels right to me.", "confidence": 85}),
        "professor": _professor,
        "joker": lambda prompt: json.dumps({"choice": 2, "reason": "Option two made me laugh, so it must be true.", "confidence": 35}),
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


def set_override(game, step, value):
    """Set a lasting override (used by the eval harness through POST /internal/fake). None removes it."""
    with _lock:
        if value is None:
            _overrides.pop((game, step), None)
        else:
            _overrides[(game, step)] = value


def clear_overrides():
    with _lock:
        _overrides.clear()
