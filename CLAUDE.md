# AI Arcade: project memory

## Project
Three AI games behind one FastAPI gateway and one Nuxt 4 web app.
- Midnight Mansion = LangChain + LangGraph, folder mystery/
- Fridge Wars = CrewAI, folder kitchen/
- Quiz Showdown = Google ADK, folder quiz/
- gateway/ owns accounts, JWT cookies, rate limits, results, leaderboards.
- web/ (Nuxt 4) is the only thing the browser talks to.
Specs (kept locally, git-ignored, not in the repository): docs/spec/STUDENT_BRIEF.md (what to hand in, marking) and docs/spec/BACKEND_LOGIC_HANDOUT.pdf (55 pages, stages 1-11; read it 20 pages at a time).
Framework examples (read-only, git-ignored): reference/twenty_questions_game and reference/SupportDesk_Langgraph (LangGraph), reference/crewai and reference/CrewAi_SupportDesk (CrewAI), reference/google_adk (ADK). Copy their structure and import style, not their bugs.

## Golden rule
The model writes words. Plain Python decides outcomes: guilt, allergies, pass score, retries, points, timers, limits, sign-in, ownership. If a wrong model answer could make a game unfair or unsafe, code decides it and the model never sees the secret.

## Working rules
1. Use the handout's file, function and constant names exactly. Its skeletons show the shape, not final code. The PDF text has line-wrap damage inside code (for example 'sessionmak er'); repair by meaning.
2. Never open, print or commit .env, *.pem, *.key, *.db. Edit only .env.example (names, no values).
3. LLM_PROVIDER=fake is the default. Run a real model, report.py with a real provider, or evals --model real only when the user asks for it in that same message.
4. Never git push, tag or publish. Commit locally when a prompt is finished and its checks pass.
5. One virtualenv per service: gateway/.venv, mystery/.venv, kitchen/.venv, quiz/.venv, and .venv at the repo root for report.py, evals, scripts and tests/. Run each service's tests from inside its own folder, never one pytest across services (llm.py, models.py, rules.py, main.py exist in several services and would collide). The venv python is .venv/bin/python on Linux and macOS, .venv/Scripts/python on Windows.
6. Python 3.11+. If a framework will not install on the newest Python use 3.12. After tests pass, pin exact versions in that service's requirements.txt.
7. Every finished prompt: tests pass; deviations go to docs/DECISIONS.md; docs/NOTES/<stage>.md has 3-5 plain-English lines per file (what it does, why it exists, what code owns) so the student can explain it in their own words.
8. Before coding give a short plan. After coding run the checks, fix failures, then report: files changed, commands run with results, anything not done.
9. Tests use the fake model, SQLite (DATABASE_URL=sqlite:///...) and fakeredis, so they need no Docker and no key.
10. Repo tooling is Python scripts in scripts/, not shell scripts, so it works on Windows and Linux.

## Layout
shared/ arcade.py fake_model.py recorder.py service.py logs.py tracing.py (on PYTHONPATH, imported as arcade, recorder, and so on)
harness/ guard.py (on PYTHONPATH)
gateway/ config.py db.py accounts.py mailer.py security.py limits.py proxy.py results.py main.py tests/ requirements.txt
mystery/ data/(case.json solution.json case_files/) case.py case_search.py llm.py graph.py games.py main.py tests/
kitchen/ rules.py models.py llm.py crew.py flow.py jobs.py main.py tests/
quiz/ rules.py models.py llm.py quiz_agents/(__init__.py agent.py) engine.py main.py tests/
web/ Nuxt 4: app/(pages layouts components composables middleware) server/(api middleware utils)
evals/ cases/ graders.py run.py results/
tests/ shared/ system/ attacks/ helpers/
scripts/ setup.py start.py stop.py tidy_env.py api_docs.py ask_fake.py check_settings.py adk_web.py run_attacks.py scan_secrets.py selfcheck.py build_player.py
docker/ make_secrets.py entrypoint.sh
docs/ spec/ (local only) NOTES/ attacks/ screenshots/ DECISIONS.md
reference/ (git-ignored)
Root files: report.py arcade.json docker-compose.yml Caddyfile README.md DEVELOPING.md ARCHITECTURE.md HARNESS.md SECURITY.md PRODUCTION.md .env.example .gitignore

## Git rules
Ignore: .env and .env.* (but not .env.example), .venv/, venv/, node_modules/, __pycache__/, *.pyc, *.pem, *.key, *.db, *.sqlite*, logs/, .nuxt/, .output/, dist/, build/, reference/, reports/raw/, runtime data folders.
Do NOT ignore reports/ or evals/results/ as a whole: the grader reads the committed final files (Decision 1).

## Ports
web 3100, gateway 8300, mystery 8301, kitchen 8302, quiz 8303, postgres 5432, redis 6379, mailpit smtp 1025 and web 8025, phoenix 6006, adk web 8000.

## Settings (.env.example lists these names with no values)
LLM_PROVIDER LLM_MODEL LLM_API_KEY LLM_BASE_URL LLM_MAX_RETRIES LLM_TIMEOUT_SECONDS PRICE_INPUT_PER_M PRICE_OUTPUT_PER_M SPENDING_LIMIT_USD
DATABASE_URL GAMES_DATABASE_URL REDIS_URL RATE_LIMIT_BACKEND (redis or memory)
JWT_SECRET INTERNAL_SECRET COOKIE_SECURE (auto, always, never) COOKIE_REFRESH_PATH TRUSTED_PROXIES
SITE_URL SMTP_HOST SMTP_PORT SMTP_USER SMTP_PASSWORD MAIL_FROM
GATEWAY_URL MYSTERY_URL KITCHEN_URL QUIZ_URL NUXT_GATEWAY_URL
SERVICE_NAME LOG_LEVEL LOG_DIR TRACE_ENDPOINT CALL_LOG_PATH
ARCADE_MODE (developer or player) ARCADE_DATA_DIR FAKE_LEAKY
Model settings mean the same for every framework: LLM_MODEL is the bare model name; each adapter adds the provider prefix itself (LangChain init_chat_model(model, model_provider), CrewAI LLM(model='provider/model'), ADK LiteLlm(model='provider/model')).

## Decisions (override the handout and brief; docs/DECISIONS.md gives reasons)
1. reports/ and evals/results/ are committed (grader reads them); only reports/raw/ is ignored. (Brief section 10 and 10.1 disagree.)
2. Limits follow the brief table: login 5 failures per 15 min per IP+email (count failures only, clear on success), register 10 per hour per IP, forgot 3 per hour per IP+email, actions 30 per minute per player, new games 10 per hour per player, leaderboard 30 per minute per player. Redis keys use a hash of the key, never the email or IP.
3. Spend caps per player per day: DAILY_MODEL_ACTIONS=300 and DAILY_MODEL_TOKENS=200000; either one stops new model calls (429, code budget_exhausted).
4. fake_model: answers per game AND step, a value is a string or a function of the prompt; test-time overrides and failure injection; FAKE_LEAKY=1 makes the fake parrot any prompt line starting with SECRET:, KEY: or SOLUTION: (used by attack tests). The handout's single answer per game cannot serve multi-agent games.
5. recorder: handout signature kept; adds run, request_id, player_id, ended; persists JSON lines to CALL_LOG_PATH; every game service exposes GET and DELETE /internal/calls (internal secret) because report.py is another process.
6. Result.user_id is ForeignKey(users.id, ondelete CASCADE); SQLite connections run PRAGMA foreign_keys=ON.
7. hmac.compare_digest is called on bytes (str with non-ASCII raises TypeError).
8. JWT sub is a string (PyJWT rejects an int). Claims: sub, iat, exp, jti, role, ver.
9. RefreshToken table added (token_hash, user_id, family_id, expires_at, used_at, revoked_at). Reuse of a used refresh token = theft: revoke the family and bump token_version. Sign-out also denylists the access jti until it expires.
10. ALLOWED_PATHS entries carry the method ('POST games/{id}/ask'); allowed(game, path, method='GET'); forward_stream() exists for server-sent events. Client-sent x-internal-secret and x-player-id are always dropped.
11. Nutrition gets allergens_found (logged when model and code disagree). The code check decides.
12. Games bind 127.0.0.1 outside Docker and 0.0.0.0 inside containers; compose publishes them only on 127.0.0.1 and web on 3100.
13. In mystery/graph.py use 'import case' and call case.judge, so the node named judge cannot shadow it.
14. Tests run per service folder.
15. docker compose up must work with no .env: a secrets-init service generates JWT_SECRET, INTERNAL_SECRET and the Postgres password into a volume; LLM_PROVIDER defaults to fake.
16. reports/summary.json has per-game objects under 'games' and identically as top-level keys, plus percentile_method; evals/results/<date>.json 'passed' is a count and 'game_pass' a boolean. The brief is ambiguous; ask the instructor.
17. Games push finished results to POST {GATEWAY_URL}/internal/results (internal secret, idempotent by game_ref, unreachable from the browser). If the push fails, retry on the next GET of that game.
18. The reset link puts the token in the URL fragment (/reset#token=...), never a query string; the page reads it, POSTs it in the body and clears the hash.
19. Validation errors never echo input (FastAPI's default 422 repeats submitted values, including passwords). One error shape everywhere: {message, code, retry_after optional}.
20. Cookie Secure flag is on whenever the request came over HTTPS (COOKIE_SECURE=auto, trusted x-forwarded-proto); test clients do not send Secure cookies back over plain http.
21. Mystery secrecy tests: the killer is also a public suspect, so the name alone may appear in prompts. Use (a) a canary string in solution.json that must never appear anywhere, (b) an invariance test: prompts are identical whichever suspect is the killer, (c) only case.judge reads solution.json.
22. Kitchen when redos run out: serve the best attempt if its score is at least MIN_SERVE_SCORE (5), else refuse. Chef and nutritionist are one crew run (step 'cook').
23. Do not copy reference bugs: twenty_questions llm.py 'options = openai_settings' (missing call), graph.py line('host':answer), state.get('used,0'), add_conditional_edges('reveal', END).

## Commands
Setup: python scripts/setup.py. Start: python scripts/start.py. Stop: python scripts/stop.py.
Service tests: cd <service> then .venv python -m pytest. Shared tests: root .venv python -m pytest tests/shared.

## 3D upgrade (Prompts 17-26)
Rules for all 3D work: docs/3D_UPGRADE_RULES.md. Results: docs/3D_ACCEPTANCE.md.
Run the arcade for 3D work with the practice model: python scripts/start.py --practice.
No Classic view and no gameplay panel: every game is the shared GameShell (large 3D stage, play through scene picks and in-world canvas surfaces (Decision 129), hotspot buttons for keyboard; WASD walking + E in Mansion and kitchen via scene/walker.ts; no app fullscreen); a graphics failure shows Retry in the shell (Decisions 119, 121, 122).
