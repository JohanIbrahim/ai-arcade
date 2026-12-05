import json
from pathlib import Path

DATA = Path(__file__).parent / "data"
MAX_QUESTIONS = 12
MAX_QUESTION_LENGTH = 200

PUBLIC = json.loads((DATA / "case.json").read_text(encoding="utf-8"))
SUSPECTS = {s["id"]: s for s in PUBLIC["suspects"]}
ROOMS = {r["id"]: r for r in PUBLIC["rooms"]}
WEAPONS = {w["id"]: w for w in PUBLIC["weapons"]}
CLUES = {clue["id"]: clue["text"] for room in PUBLIC["rooms"] for clue in room["clues"]}

# Authored evidence rules (Decision 125): which clue disproves which recorded statement. Public case design, read
# by code only; it says nothing about who did it, so prompts stay identical whoever the culprit is.
EVIDENCE = json.loads((DATA / "evidence.json").read_text(encoding="utf-8"))
MAX_STRIKES = int(EVIDENCE["max_strikes"])
STATEMENTS = {s["id"]: s for s in EVIDENCE["statements"]}
RELEVANT = {(r["clue"], r["statement"]): r for r in EVIDENCE["relevant"]}
INCONCLUSIVE = {(r["clue"], r["statement"]): r for r in EVIDENCE["inconclusive"]}


def clue_texts(clue_ids):
    return [CLUES[clue_id] for clue_id in clue_ids if clue_id in CLUES]


def ruling(clue_id, statement_id):
    """Code decides what a presented clue proves: relevant (a lie is exposed), inconclusive (no penalty) or
    irrelevant (one strike). The model never decides this."""
    rule = RELEVANT.get((clue_id, statement_id))
    if rule:
        return {"kind": "relevant", "proof": rule["proof"], "admission": rule["admission"]}
    rule = INCONCLUSIVE.get((clue_id, statement_id))
    if rule:
        return {"kind": "inconclusive", "explanation": rule["explanation"]}
    return {"kind": "irrelevant"}


def judge(suspect_id, weapon_id):
    solution = json.loads((DATA / "solution.json").read_text(encoding="utf-8"))
    return suspect_id == solution["killer"] and weapon_id == solution["weapon"]
