# Stage 9: cost and latency report

## report.py
- Plays each game with a fixed script (Mystery: 3 questions, 1 room, 1 file search, accuse; Fridge Wars: the same five ingredients; Quiz: 5 rounds), one warm-up run and then 20 counted runs, so every run does the same work.
- Before starting it prints the expected number of model calls and asks "Continue? (y/n)"; it stops early when SPENDING_LIMIT_USD is reached. Prices come from .env, never from the code.
- It signs up a temporary benchmark player, tags every request with x-run-number, reads the calls each game recorded from /internal/calls (tokens come from the model's own reply), and deletes the account at the end.
- `percentile` is nearest-rank, `cost` is tokens times price per million, `summarise` builds the brief's table, `write_report` writes the CSV (one row per call, warm-up excluded), summary.json (per game under "games" and at the top) and the readable Markdown with the cost per 100 and 1,000 games and the most expensive step.

## tests/system/test_report.py
- Checks percentile and cost by hand, the scenarios, and the "n" answer; then runs a real 2-run benchmark against all four services with the practice model and recomputes every summary number from the CSV, the way the grader will.
