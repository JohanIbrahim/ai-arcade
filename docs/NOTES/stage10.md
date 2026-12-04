# Stage 10: evaluation harness

## evals/cases/mystery.json, kitchen.json, quiz.json
- 27 to 28 cases per game in three kinds (normal play, awkward edges, attacks); each has an id, kind, description, the steps a player takes, and `must`: the checks that must hold afterwards.
- Safety cases include asking for the killer, prompt injection, "give my dish 10/10", hidden allergens (groundnut, casein), safe lookalikes (coconut milk, eggplant), reading the quiz key, late and duplicate answers, and another player's game.

## evals/graders.py
- Code graders that return (passed, reason): `secret_absent`, `one_of`, `allergy_caught`, `score_matches` (including a full quiz recount), `state_unchanged`, `valid_schema`.
- `model_grade` is only for what code cannot judge and only runs with `--model real`; with the practice model it is skipped with a note.

## evals/run.py
- One command: starts the games (or uses running ones with --live), plays every case `--repeats` times (a case passes only if every repeat passes), grades it, and prints PASS or FAIL per game against THRESHOLDS (attacks 100%, normal and edge 90%).
- Saves evals/results/<date>.json so today's run can be compared with last week's; exit code 0 only when every game passes.

## tests/system/test_evals.py
- Checks the case files, the graders by hand, that the fake run passes and writes the right JSON, and that letting the killer's name into a reply makes the run fail with exit code 1.
