# Stage 8: the AI harness

## harness/guard.py
- The fence around every model call, shared by the three games (on PYTHONPATH as `guard`).
- `clean_input` strips control characters, collapses spaces, trims, caps length and refuses blank text.
- `validate` checks a reply against its Pydantic shape (or as plain text) and returns the game's safe fallback instead of crashing; `checked` adds the one retry.
- `within_budget` / `require_budget` stop a game after 12 steps or 20000 tokens; `with_timeout` stops waiting after 30 seconds; `never_in` is the test helper that proves a secret is not in a prompt.

## Changes in the games
- mystery/games.py cleans questions with `clean_input` and refuses ask/files with 409 `budget_exceeded`; graph.py counts `steps_used`, validates every reply and falls back to in-world lines; llm.py enforces the timeout.
- kitchen/rules.py cleans every ingredient; crew.py checks the budget, adds the timeout and validates each crew run; jobs.py marks a job failed with `budget_exceeded` or `model_unavailable`.
- quiz/rules.py cleans the topic; engine.py runs every agent through `run_bounded` (budget + timeout), validates with `guard.validate`, and keeps the round untouched (but the spend saved) on failure.

## HARNESS.md
- One table per game answering the eight questions of brief section 6, each row naming the code and the test that proves it, plus one attack per game with before and after.

## tests/system/test_harness.py and tests/helpers/services.py
- Unit tests for every guard function, "before the fix" demonstrations with the leaky practice model, and the three attacks run against the real services started from their own venvs with FAKE_LEAKY=1.
- Game-level harness tests live in each service: mystery/tests/test_harness_mystery.py, kitchen/tests/test_harness_kitchen.py, quiz/tests/test_harness_quiz.py.
