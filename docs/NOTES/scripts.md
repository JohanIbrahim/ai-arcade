# Stage 14: repo scripts and attack tests

## scripts/arcade_runner.py
The shared engine behind start.py, stop.py and (later) the player launcher. It knows the five processes and
their ports, builds the settings every process gets (addresses, data folder, which proxy to trust, practice model
by default) and starts, checks and stops them. Standard library only, so it runs before any virtualenv exists.

## scripts/setup.py
Checks Python 3.11+ and Node 22+, creates one virtualenv per service plus the root one, installs each
requirements.txt and runs `npm install` in web/ (`--build-web` also builds the pages). Safe to run again.
It never creates or reads .env; without one the practice model is used.

## scripts/start.py and scripts/stop.py
start.py checks the virtualenvs, the web build, model settings and free ports, starts the gateway, the three games
and the web server on 127.0.0.1, writes their PIDs to .arcade_pids.json and waits until /api/health shows every
game up. Without DATABASE_URL / REDIS_URL it uses SQLite in data_runtime/ and in-memory limits. stop.py stops
the recorded PIDs (web first) and removes the file. `--foreground` keeps it attached so Ctrl+C stops everything.

## scripts/adk_web.py
Opens Google ADK's own developer UI on http://127.0.0.1:8000 for the quiz agents, from quiz/.venv, so you can
watch the writer and panel agents' events and state. A developer tool; the game never needs it.

## scripts/scan_secrets.py
Looks through the files git would publish and every past commit for .env files, private keys, real-looking API
keys and hard-coded secrets, and checks .env.example has no values. Ignored files (your real .env) are never
opened and hits are printed masked. Exit 1 if anything is found: a leaked key must be revoked, not just deleted.

## scripts/run_attacks.py
Attacks a running arcade like the instructor's checker: weak and duplicate sign-ups, the login limit (429 +
Retry-After, spoofed X-Forwarded-For), forged and alg=none tokens, refresh-token replay, another player's game,
the game ports without the secret, forged results, prompt injection on all three games, and a scan of every reply.
Each check prints PASS/FAIL with a reason; exit 0 only when every attack is stopped.

## scripts/selfcheck.py
The instructor's file checks run on yourself: arcade.json, compose rules, .env.example, the markdown hand-ins
(no empty cells, no [STUDENT TO FILL]), eval cases and results, the cost report (recomputes summary.json from
the CSV and checks cost = tokens x price), git hygiene and the secret scan. FAIL lines say what is missing.

## tests/attacks/test_security_attacks.py and tests/system/test_scripts.py
The attack suite runs once against real service processes (fake model, SQLite, no Docker) and each attack is its
own test. test_scripts.py checks the scanner on a scratch git repo, the report recomputation, and the runner
settings (player mode uses memory limits and its own data folder; no uvicorn proxy headers).

## PostgreSQL for developers (2026-12-04)
- start.py database_target(): reads DATABASE_URL and returns PostgreSQL or SQLite, host, port and database name, never the password.
- start.py check(): if DATABASE_URL points at PostgreSQL and nothing answers on that host and port, it refuses to start and says how to start the PostgreSQL service. After start it prints which database is in use.
- Why: the developer instructions put accounts and results in a local PostgreSQL; a typo in .env should be caught before five processes start, not as a crash in the gateway log.
