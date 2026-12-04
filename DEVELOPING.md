# Developing the AI Arcade

How to set up, start, test and stop the Developer build; where everything lives; how to add a game; and the
rules for working together. How a request travels is in [ARCHITECTURE.md](ARCHITECTURE.md).

## Prerequisites

| Tool | Version | Why |
|---|---|---|
| Python | 3.12 (3.11+ for the gateway) | The services, scripts, tests and evals. CrewAI and ADK are pinned and tested on 3.12 |
| Node.js | 22 LTS or newer | The Nuxt 4 web app |
| Docker with Compose | recent | The full stack: PostgreSQL 16, Redis 7, Mailpit, Caddy (HTTPS) |
| Git | any | Version control |

## Set up, start, stop

```powershell
python scripts/setup.py --build-web
```
```powershell
python scripts/start.py
```
```powershell
python scripts/stop.py
```

- `setup.py` creates one virtualenv per service plus `.venv` at the root, installs each `requirements.txt`, runs
  `npm install` in `web/` and (with `--build-web`) builds the pages. Run it again after pulling new requirements.
  `--only quiz,web` limits it.
- `start.py` starts gateway, mystery, kitchen, quiz and web on 127.0.0.1, waits until `/api/health` shows every
  game up, and prints the address. Useful flags: `--web dev` (Nuxt hot reload), `--foreground` (Ctrl+C stops all),
  `--https` (when you run `caddy run --config Caddyfile` in front), `--mode player` (try the Player build's mode).
- **Database: PostgreSQL.** Before the first start, create a login and database `arcade_dev` in your local
  PostgreSQL and set `DATABASE_URL=postgresql+psycopg://arcade_dev:<password>@localhost:5432/arcade_dev` in `.env`
  (step by step: [RUNNING.md](RUNNING.md), parts B2 and B3). The gateway creates its tables on start; `start.py`
  checks that PostgreSQL answers and prints which database it uses. Game state stays in one SQLite file per game in
  `data_runtime/`, as in Docker. If `DATABASE_URL` is empty the gateway falls back to SQLite in `data_runtime/`
  (and says so), which is what the automated tests use.
- Other defaults: the practice model (`LLM_PROVIDER=fake`), in-memory limits (Redis if `REDIS_URL` is set), and
  secrets generated once into `data_runtime/dev_secrets.env`. To use a real model, copy `.env.example` to `.env`
  and fill in the `LLM_` and `PRICE_` settings. `.env` is git-ignored: never commit it, never paste its values.
- The full system, as the grader runs it: `docker compose up --build` (https://arcade.localhost or
  http://localhost:3100). `docker compose down` stops it; `docker compose down -v` also deletes its data.
- Logs: `data_runtime/logs/<service>.jsonl` (one JSON object per line) and `<service>.out` (process output).

## Folder map

| Folder or file | What is in it |
|---|---|
| `shared/` | Code every Python service imports: settings (`arcade.py`), the practice model, the model-call recorder, the app factory with request IDs and refusals (`service.py`), structured logs, optional tracing |
| `harness/guard.py` | Input cleaning, output validation, step and token budgets, model timeouts, safe fallbacks |
| `gateway/` | Accounts (Argon2id), JWT cookies, refresh-token rotation, rate limits, the allow-listed proxy to the games, results and leaderboards |
| `mystery/` | Midnight Mansion (LangGraph). `data/case.json` is public; `data/solution.json` is read only by `case.judge` |
| `kitchen/` | Fridge Wars (CrewAI): rules and allergy checks in `rules.py`, the crew, the order flow and background jobs |
| `quiz/` | Quiz Showdown (Google ADK): `quiz_agents/` (writer and panel agents), `engine.py` (rounds, timer, scores) |
| `web/` | Nuxt 4: `app/` (pages, components, composables) and `server/api/` (the only door to the gateway) |
| `evals/` | `cases/<game>.json`, `graders.py`, `run.py`, `results/<date>.json` |
| `report.py` | The 20-games-per-game cost and latency report; writes `reports/` |
| `tests/` | `shared/` (logs, tracing, service helpers), `system/` (real processes), `attacks/` (the attack suite) |
| `scripts/` | setup, start, stop, adk_web, scan_secrets, run_attacks, selfcheck, player launcher and bundle builder |
| `docker/`, `Dockerfile`, `docker-compose.yml`, `Caddyfile` | Containers, generated secrets and HTTPS |
| `docs/` | The brief and handout (`spec/`), per-stage notes (`NOTES/`), `DECISIONS.md` (every deviation and why) |
| `arcade.json` | The map of pages and endpoints the instructor's checker reads |

## Ports

| Service | Port | Reachable from |
|---|---|---|
| web (Nuxt) | 3100 | the browser (127.0.0.1) |
| gateway | 8300 | web only in practice; 127.0.0.1 |
| mystery / kitchen / quiz | 8301 / 8302 / 8303 | the gateway (internal secret required) |
| Caddy (Docker) | 80 / 443 | the browser, https://arcade.localhost |
| PostgreSQL / Redis (Docker) | 5432 / 6379 | containers only (not published) |
| Mailpit (Docker) | 1025 SMTP, 8025 web | 127.0.0.1 |
| Phoenix (optional traces) | 6006 | 127.0.0.1 |
| ADK web UI | 8000 | 127.0.0.1, `python scripts/adk_web.py` |

## Why one virtualenv per service

LangGraph, CrewAI and ADK pin different versions of the same packages (httpx, pydantic), and `llm.py`, `rules.py`,
`models.py` and `main.py` exist in several services. Each service therefore has its own `.venv` and runs its own
tests from its own folder; one pytest across services would mix modules. The root `.venv` holds only what
`report.py`, `evals/`, `scripts/` and `tests/` need (they start the services as separate processes).

## API docs

The services keep FastAPI's `/docs`, `/redoc` and `/openapi.json` off (the checker attacks open docs). For a
read-only Swagger page, run `<service>/.venv/Scripts/python scripts/api_docs.py <service>` and open
http://127.0.0.1:8390/docs (gateway; mystery 8391, kitchen 8392, quiz 8393). It imports the same app with the
practice model, throw-away secrets and a temporary data folder, never reads `.env`, and has "Try it out" off.
`--print` lists the endpoints instead.

## Tests, evals, attacks

| What | Command (from the repo root) |
|---|---|
| Gateway tests | `cd gateway; .venv\Scripts\python -m pytest; cd ..` |
| Mystery / kitchen / quiz tests | the same inside `mystery`, `kitchen`, `quiz` |
| Shared, system and attack tests | `.venv\Scripts\python -m pytest` (needs the service venvs; the web tests need `--build-web`) |
| Only the attack suite | `.venv\Scripts\python -m pytest tests/attacks` |
| Eval gate, practice model | `python evals/run.py --model fake` (exit 0 = every game passed) |
| Eval gate, real model | `python evals/run.py --model real --repeats 3` (costs money) |
| Attacks on a running arcade | `python scripts/run_attacks.py` (or `--base-url https://arcade.localhost`) |
| Secret scan | `python scripts/scan_secrets.py` |
| Hand-in self-check | `python scripts/selfcheck.py` |
| Cost report | `python report.py --runs 20 --yes` (real model, costs money) |

On Linux and macOS use `.venv/bin/python` instead of `.venv\Scripts\python`.

Web (from `web/`): `npm test` (vitest: gate, timing, graphics settings) and the production build
`node node_modules/@nuxt/cli/bin/nuxi.mjs build` (also run by `start.py`). `tests/system/test_web_bundle_secrecy.py`
scans the built client for private game data. There is no TypeScript type check (`vue-tsc` is not installed).

### 3D notes

Rules: `docs/3D_UPGRADE_RULES.md`; progress and results: `docs/3D_PROGRESS.md`, `docs/3D_ACCEPTANCE.md`. Scenes are
procedural three.js code in `web/app/scene/` (assets: `docs/3D_ASSETS.md`), loaded lazily by
`components/GameScene.client.vue` inside the shared `components/GameShell.vue`. Use the practice model
(`python scripts/start.py --practice`). Test hooks on a game page: `?gfx=fail` (start fails), `?gfx=stall` (start
never finishes, 10 s timeout) and `?gfx=bench` (renderer measurements, `docs/3D_PERFORMANCE.md`). The built files
are served pre-compressed (`nitro.compressPublicAssets`); every scene file ships inside `web/.output`, which
start.py, Docker and the Player bundle all serve.

All tests use the practice model, SQLite and in-memory or fake Redis: no Docker and no key. Every finished change
keeps them green.

## Adding a fourth game

1. Make `<game>/` like the others: `main.py` built with `service.make_app(...)`, routes that depend on
   `from_gateway` (internal secret + player ID), its own `requirements.txt`, `.venv` and `tests/`.
2. Keep the golden rule: the model writes words, code decides outcomes. Secrets go in a file only code reads;
   put a canary string in it and test that the canary never reaches a prompt or a reply.
3. Wrap every model call with `harness/guard.py` (clean input, validate output, step and token budget, timeout,
   fallback) and `logs.timed_model_call` so it is recorded and priced.
4. Push finished results with `arcade.report_result(...)` (idempotent by `game_ref`).
5. Gateway: add the base URL to `proxy.py`, its paths with methods to `ALLOWED_PATHS`, its outcomes and ranking
   rule to `results.py`, and `<GAME>_URL` to `.env.example`.
6. Web: add it to `GAMES` in `web/server/utils/gateway.ts`, a page under `app/pages/games/`, and its card.
7. Add `evals/cases/<game>.json` (20+ cases with normal, edge and attack), a `EXPECTED_CALLS` entry and a scenario
   in `report.py`, its port to `scripts/arcade_runner.py`, a service to `docker-compose.yml` and `arcade.json`.
8. Write the decision and the notes (`docs/DECISIONS.md`, `docs/NOTES/`).

## Working together

- **Join** by forking and opening a pull request, or ask to be added as a collaborator.
- **Branch** for every change (`feature/quiz-timer`, `fix/allergy-alias`); never push straight to `main`.
- **Before every pull request**, run and paste the results into the description:
  1. the service tests you touched and `.venv\Scripts\python -m pytest`,
  2. `python evals/run.py --model fake` (and `--model real` if you changed a prompt or the model),
  3. `python scripts/scan_secrets.py`.
- **Never commit** `.env`, keys, `*.pem`, `*.key`, databases or `reference/`. A key that was ever committed must be
  revoked at the provider; deleting it from the repository is not enough.
- **Deviations** from the brief or handout go into `docs/DECISIONS.md` with the reason.
- **Small pull requests**, one topic each, with a reviewer who did not write it.
