"""The built web app (what every browser downloads) carries no private game data.

The 3D upgrade added scene code, scene data and lobby images to the client. None of it may contain the mystery
solution (its canary string, or any text of solution.json beyond public suspect/weapon names) or the quiz's
question bank with its answer order. Public names are allowed: every suspect, room and weapon is on screen anyway,
so the test looks for the canary and for whole private sentences, not for names (see Decision 21).

Needs a built app (web/.output, made by start.py or `nuxi build`); skipped otherwise.
"""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "web" / ".output" / "public"
TEXT_SUFFIXES = {".js", ".css", ".html", ".json", ".mjs", ".svg", ".txt"}

pytestmark = pytest.mark.skipif(not PUBLIC.is_dir(), reason="web/.output not built")


def client_text() -> str:
    parts = []
    for path in PUBLIC.rglob("*"):
        if path.is_file() and path.suffix in TEXT_SUFFIXES:
            parts.append(path.read_text(encoding="utf-8", errors="ignore"))
    return "\n".join(parts)


def test_bundle_has_no_mystery_solution():
    solution = json.loads((ROOT / "mystery" / "data" / "solution.json").read_text(encoding="utf-8"))
    text = client_text()
    assert solution["canary"] not in text
    assert "solution.json" not in text
    # Any long private string of the solution (motive, timeline, ...) must stay on the server.
    private = [v for v in solution.values() if isinstance(v, str) and len(v) > 40]
    for value in private:
        assert value not in text


def test_bundle_has_no_quiz_question_bank():
    import sys
    sys.path.insert(0, str(ROOT / "shared"))
    import fake_model  # noqa: E402  (the practice model's quiz bank: correct answer listed first)

    def questions(node):
        if isinstance(node, dict):
            if isinstance(node.get("question"), str):
                yield node["question"]
            for value in node.values():
                yield from questions(value)
        elif isinstance(node, (list, tuple)):
            for value in node:
                yield from questions(value)

    found = list(questions(fake_model.QUIZ_BANK))
    assert found, "the practice quiz bank moved: update this test"
    text = client_text()
    for question in found:
        assert question not in text
