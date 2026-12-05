# Running the AI Arcade on Windows: a step-by-step guide

This guide is for Windows 10 and 11 and uses **Command Prompt (CMD)** for every command. It covers three ways to
run the arcade, the first-time setup, every-day starting and stopping, and what to do when something goes wrong.

Most commands are labelled:

| Label | Meaning |
|---|---|
| **[Executed]** | Run on Windows 11 while this guide was written (2026-12-04), with the practice model (`LLM_PROVIDER=fake`) |
| **[Inspected]** | Read from the source code and scripts, but not run for this guide |
| **[Untested]** | Not run, and the source alone cannot prove it works on your computer |

The example project folder is **`C:\Projects\11_ai_arcade`**. If your copy is somewhere else, use your own path
wherever you see `C:\Projects\11_ai_arcade`. Always keep the double quotes around a path. Quotes also protect a
path that contains spaces or `&` (the folder used to write this guide contains both).

Every command in this guide uses the **practice model** (`LLM_PROVIDER=fake`). It is free and offline, and it never
contacts an AI provider. A real model is optional; this guide does not set one up.

---

## Contents

1. [Start here](#1-start-here)
2. [First-time developer setup](#2-first-time-developer-setup)
3. [Automatic developer start](#3-automatic-developer-start)
4. [Manual start: one CMD window per service](#4-manual-start-one-cmd-window-per-service)
5. [Player instructions](#5-player-instructions)
6. [Support: addresses, checklists, troubleshooting](#6-support)
7. [How this guide was checked](#7-how-this-guide-was-checked)

---

## 1. Start here

### 1.1 What runs

The arcade is five programs that talk to each other on your own computer:

| Program | Folder | Port | What it does |
|---|---|---|---|
| Web app (Nuxt) | `web\` | **3100** | The only thing your browser talks to. It passes requests on to the gateway |
| Gateway (FastAPI) | `gateway\` | **8300** | Accounts, sign-in cookies, rate limits, results, leaderboards |
| Midnight Mansion (FastAPI + LangGraph) | `mystery\` | **8301** | The detective game |
| Fridge Wars (FastAPI + CrewAI) | `kitchen\` | **8302** | The kitchen game |
| Quiz Showdown (FastAPI + Google ADK) | `quiz\` | **8303** | The quiz game |

All five listen on `127.0.0.1` only, so other computers cannot reach them. You always play at
**http://localhost:3100**.

### 1.2 Three ways to run it

| Way | Who it is for | What you need | Where your data goes |
|---|---|---|---|
| **Developer mode** (sections 2-4) | Someone working on the code | The repository, Python 3.12, Node.js 22 or newer | `C:\Projects\11_ai_arcade\data_runtime\` (or PostgreSQL if you set that up) |
| **Source player mode** (section 5A) | Someone who has the repository and wants to play the way a player does | The same as developer mode, after the developer setup | `%LOCALAPPDATA%\AIArcade\` |
| **Packaged Player** (section 5B) | A player who should not install anything | `AI-Arcade-Setup-<version>.exe` or the Player zip. Python, Node.js and the code are inside it | `%LOCALAPPDATA%\AIArcade\` |

Developer mode has two ways to start:

- **Automatic** (section 3): one command starts all five programs.
- **Manual** (section 4): you start each program yourself in its own CMD window. Use this to watch one service's
  output, or to debug it.

> **Only one arcade can run at a time.** Every method uses the same five ports. Before you start one method, stop
> any other: the automatic stack, the manual windows, the Player app and Docker.

### 1.3 Prerequisites

| Tool | Needed for | Required? | Version | How to check (in CMD) |
|---|---|---|---|---|
| Python | Developer mode, source player mode, building the Player | **Required** for those | **3.12** (3.11 is the minimum; the AI frameworks are pinned and tested on 3.12) | `py -3.12 --version` |
| Node.js | Developer mode, source player mode, building the Player | **Required** for those | **22 or newer** (`web\package.json` says `"node": ">=22"`) | `node --version` |
| Git | Getting the code with `git clone` | Optional (a downloaded zip of the repository works too) | any | `git --version` |
| PostgreSQL | Keeping developer accounts in PostgreSQL instead of SQLite | Optional | 16 or newer | `sc query state= all \| findstr /I postgresql` |
| Redis | Keeping rate-limit counters in Redis instead of memory | Optional | any recent | Only if you set `REDIS_URL` |
| Docker Desktop | The optional all-in-one Docker stack (section 6.4) | Optional | any recent | `docker --version` |
| Inno Setup 6 | Building `AI-Arcade-Setup-<version>.exe` yourself | Optional (without it you still get the Player folder and zip) | 6 | Installed by `winget install JRSoftware.InnoSetup` |
| A web browser with WebGL | Playing the 3D games | **Required** | a current Chrome, Edge or Firefox | Open the arcade (section 6.5 covers graphics problems) |
| **Nothing** | The packaged Player (section 5B) | Python, Node.js and Docker are **not** needed: the Player bundle contains its own Python 3.12 and Node.js | | |

The machine used for this guide had Python 3.14 as its default `python` and 3.12 installed alongside it. That is
why the setup command uses `py -3.12`: the `py` launcher picks a specific version.

### 1.4 Open CMD and find the project

1. Press **Windows key + R**, type `cmd` and press **Enter**. A black Command Prompt window opens.
2. Go to the project folder. `cd /d` changes the drive and the folder together:

   ```cmd
   cd /d "C:\Projects\11_ai_arcade"
   ```

   Expected: the prompt now ends with `C:\Projects\11_ai_arcade>`. If you see *"The system cannot find the path
   specified"*, the path is wrong: open the folder in File Explorer, click the address bar and copy the real
   path.
3. Confirm that you are in the right folder **[Executed]**:

   ```cmd
   dir /b arcade.json
   ```

   Expected: `arcade.json`. If you see *"File Not Found"*, you are in the wrong folder.

### 1.5 Check your versions

Run these one at a time in the same CMD window **[Executed]**:

```cmd
py -0p
```

Expected: a list of installed Pythons, including a line that starts with `-V:3.12`. If 3.12 is missing, install
Python 3.12 from https://www.python.org/downloads/windows/ and tick **Add python.exe to PATH**.

```cmd
py -3.12 --version
```

Expected: `Python 3.12.x`.

```cmd
node --version
```

Expected: `v22.x.x` or newer (the machine for this guide had `v26.14.0`). If you see *"'node' is not recognized"*,
install the Node.js LTS from https://nodejs.org, then **close and reopen CMD**.

Optional:

```cmd
git --version
```

```cmd
docker --version
```

### 1.6 Choose a launch method

| I want to... | Go to |
|---|---|
| Set up the repository for the first time | Section 2, then section 3 |
| Start everything with one command (most people) | Section 3 |
| Watch or debug one service in its own window | Section 4 |
| Play the way a player does, from the repository | Section 5A |
| Install or hand someone the Player app | Section 5B |

---

## 2. First-time developer setup

Do this **once** for each copy of the repository. Run it again only after a `requirements.txt` or
`web\package.json` changes.

### Step 1: open CMD in the project folder

- **Where:** a new CMD window.
- **Command:**

  ```cmd
  cd /d "C:\Projects\11_ai_arcade"
  ```

- **Expected:** the prompt ends with `C:\Projects\11_ai_arcade>`.
- **Next:** step 2.

### Step 2: make sure nothing old is running

- **Where:** the same CMD window.
- **Command** **[Executed]**:

  ```cmd
  python scripts\stop.py
  ```

- **Expected:** either `Nothing to stop: .arcade_pids.json is missing or empty.` (normal on a first setup), or
  `Stopped: ...` if an automatic arcade was running. This only stops processes that `scripts\start.py`
  recorded; it never touches other programs.
- **Next:** step 3.

### Step 3: create the isolated environments and install everything

- **Where:** the same CMD window.
- **Command** **[Inspected; `--help` Executed]**:

  ```cmd
  py -3.12 scripts\setup.py --build-web
  ```

- **What it does** (`scripts/setup.py`):
  1. checks for Python 3.11 or newer and Node.js 22 or newer;
  2. creates **five isolated virtual environments**, one per program, because LangGraph, CrewAI and Google ADK pin
     different package versions that cannot share one environment:
     `.venv` (repository tools, tests, evals), `gateway\.venv`, `mystery\.venv`, `kitchen\.venv`, `quiz\.venv`;
  3. upgrades pip and installs each folder's `requirements.txt` into its own environment;
  4. installs the web dependencies (`npm install` in `web\`, from `web\package-lock.json`). The script runs npm
     through `node` directly, because npm's `.cmd` wrapper breaks on folder names that contain `&`;
  5. with `--build-web`, builds the web app into `web\.output\`.
- **Expected:** a lot of install output, then:

  ```text
  Setup finished.
  No .env yet: the practice model (LLM_PROVIDER=fake) is used. ...
  Start: python scripts/start.py    Stop: python scripts/stop.py
  ```

  The middle line appears only if there is no `.env` yet. The first run takes several minutes, because the AI
  frameworks are large.
- **If it fails:** read the last lines. *"Setup failed for: kitchen"* (or another name) means that folder's packages
  did not install. Section 6.5 lists the usual causes. To redo just one part, use `--only`, for example
  `py -3.12 scripts\setup.py --only kitchen`. The parts are `root`, `gateway`, `mystery`, `kitchen`, `quiz`
  and `web`, separated by commas.
- **Other flag:** `--python PATH` creates the environments with a different Python executable. You do not need it
  when you start the script with `py -3.12`.
- **Next:** step 4.

### Step 4: check the five environments

- **Where:** the same CMD window.
- **Command** **[Executed]** (type it on one line; in an interactive window it is `%S`, not `%%S`):

  ```cmd
  for %S in (. gateway mystery kitchen quiz) do @"%S\.venv\Scripts\python.exe" --version
  ```

- **Expected:** five lines that say `Python 3.12.x`. *"The system cannot find the path specified"* means that
  environment is missing: run step 3 again.
- **Next:** step 5.

### Step 5: create your settings file safely (optional for the automatic start)

The arcade reads optional settings from a file named `.env` in the project folder. `.env.example` is the template:
it lists every setting **name** with no values. Empty settings mean safe defaults: the practice model, SQLite,
in-memory rate limits, and generated secrets.

- **Where:** the same CMD window.
- **Command** **[Executed in a scratch folder]**. It copies the template only if `.env` does **not** already
  exist, so it can never overwrite your settings:

  ```cmd
  if exist .env (echo .env already exists, leaving it unchanged) else (copy .env.example .env)
  ```

- **Expected:** `1 file(s) copied.` the first time, or `.env already exists, leaving it unchanged`.
- **Rules for `.env`:**
  - Never type it to the screen (no `type .env`), never paste it into chat or an issue, and never commit it. It is
    git-ignored.
  - Leave `LLM_PROVIDER` empty or set it to `fake`. This guide never needs a real model or API key.
  - Edit it only in a text editor: `notepad .env`.
- **Next:** step 6 if you will use the manual start (section 4). Otherwise skip to step 7.

### Step 6: shared secrets for the manual start

The services trust each other through two shared secrets:

| Secret | Used by | Purpose |
|---|---|---|
| `JWT_SECRET` (at least 32 bytes) | gateway | Signs sign-in cookies |
| `INTERNAL_SECRET` | gateway and all three games | Proves that a request to a game came from the gateway |

- **The automatic start** (section 3) needs nothing from you. If `.env` has no values, `scripts\start.py`
  generates both once into `data_runtime\dev_secrets.env` (git-ignored) and passes them to every service.
- **The manual start** (section 4) has no script to pass them along. Every Python service reads `.env` itself
  when it starts (`shared/arcade.py`, developer mode only), so put the secrets in `.env` once and every window
  sees the same values.

Generate each secret straight to the clipboard, so it never appears on the screen **[Untested]** (`clip` is the
Windows clipboard tool):

1. **Where:** the CMD window in the project folder. **Command:**

   ```cmd
   py -3.12 -c "import secrets; print(secrets.token_hex(32), end='')" | clip
   ```

   **Expected:** no output. A 64-character random value is now on the clipboard.
2. **Command:**

   ```cmd
   notepad .env
   ```

   **Expected:** Notepad opens `.env`. Find the line `JWT_SECRET=`, click just after the `=`, and press
   **Ctrl+V**. Save with **Ctrl+S**.
3. Run the command from step 1 again, to get a **different** value. In Notepad, paste it after `INTERNAL_SECRET=`.
   Save and close Notepad.
4. **Next:** step 7.

If `.env` already had values on those lines, leave them alone. The automatic start uses the same `.env` values, so
both start methods stay consistent.

### Step 7 (optional): PostgreSQL and Redis

Without these, the gateway uses the SQLite file `data_runtime\gateway.db` and keeps rate limits in memory. That is
enough to develop and play.

- **PostgreSQL:** follow [RUNNING.md](../RUNNING.md) parts B1-B3. They create the `arcade_dev` login and database,
  then set a single `.env` line, `DATABASE_URL=postgresql+psycopg://...`, in Notepad. The gateway creates its own
  tables. `scripts\start.py` checks that PostgreSQL answers before it starts anything.
- **Redis:** the rate-limit counters and the sign-out denylist (signed-out JWT IDs) live in Redis when
  `REDIS_URL` is set, otherwise in memory. A dedicated Redis in Docker, reachable only from this computer
  **[Executed]**. Port 6380 is used because another project may already hold 6379; the settings match the Redis in
  `docker-compose.yml`:

  ```cmd
  docker run -d --name ai-arcade-redis --restart unless-stopped -p 127.0.0.1:6380:6379 redis:7-alpine redis-server --save "" --appendonly no
  ```

  **Expected:** a long container ID. Check it with `docker exec ai-arcade-redis redis-cli ping` → `PONG`. Then set
  `REDIS_URL=redis://127.0.0.1:6380/0` and `RATE_LIMIT_BACKEND=redis` in `.env`, and restart the arcade.
  `http://localhost:3100/api/health` then shows `"rate_limiter":{"backend":"redis","available":true}`. Because
  of `--restart unless-stopped`, the container comes back whenever Docker Desktop starts. Counters are not saved to
  disk (the same as the Docker stack), so restarting Redis resets them. To stop using Redis, remove both lines
  from `.env` and restart.

### Step 8 (optional): a complete `.env` for a real model

Everything above works with an empty `.env`. To play with a real model, and to make the manual start and
`report.py` work without extra steps, this is the full set of settings the program uses. Fill in the values
in angle brackets yourself, in Notepad. Never paste the finished file anywhere.

For switching providers (OpenAI, Gemini), checking which model each service really runs, the task-wide
spending limit, the benchmark and the real evals, follow `docs/REAL_LLM_RUN_GUIDE_WINDOWS.md` after this step.

```text
LLM_PROVIDER=openai
LLM_MODEL=<the bare model name, for example gpt-6-luna>
LLM_API_KEY=<your key from the provider's API keys page>
PRICE_INPUT_PER_M=<US dollars per 1 million input tokens, from the provider's pricing page>
PRICE_OUTPUT_PER_M=<US dollars per 1 million output tokens>
SPENDING_LIMIT_USD=<the most report.py may spend, for example 5>
DATABASE_URL=postgresql+psycopg://arcade_dev:<password from RUNNING.md B2>@localhost:5432/arcade_dev
JWT_SECRET=<64 random characters: step 6>
INTERNAL_SECRET=<a different 64 random characters: step 6>
LLM_MAX_RETRIES=2
LLM_TIMEOUT_SECONDS=30
LOG_LEVEL=INFO
REDIS_URL=redis://127.0.0.1:6380/0
RATE_LIMIT_BACKEND=redis
COOKIE_SECURE=auto
TRUSTED_PROXIES=127.0.0.1,::1
GATEWAY_URL=http://127.0.0.1:8300
MYSTERY_URL=http://127.0.0.1:8301
KITCHEN_URL=http://127.0.0.1:8302
QUIZ_URL=http://127.0.0.1:8303
```

| Setting | Needed when | Where the value comes from |
|---|---|---|
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` | A real model. Leave all three out for the free practice model | Your provider account. The model name has no `openai/` prefix |
| `PRICE_INPUT_PER_M`, `PRICE_OUTPUT_PER_M` | `report.py` (otherwise every cost is 0) | The provider's pricing page, plain numbers such as `0.40` (no `$`) |
| `SPENDING_LIMIT_USD` | `report.py` stops early when it is reached | Your choice |
| `DATABASE_URL` | Accounts in PostgreSQL. Leave it out to use SQLite | RUNNING.md parts B2-B3 |
| `JWT_SECRET`, `INTERNAL_SECRET` | The manual start, `report.py`, `evals/run.py --live` | Generated (step 6, or `python scripts\tidy_env.py --apply` fills empty ones) |
| `LLM_MAX_RETRIES`, `LLM_TIMEOUT_SECONDS`, `LOG_LEVEL` | Optional: the same as the defaults | As shown |
| `REDIS_URL`, `RATE_LIMIT_BACKEND` | Rate limits and the sign-out denylist in Redis (step 7). Without Redis, leave out `REDIS_URL` and set `RATE_LIMIT_BACKEND=memory` | Step 7's `docker run` command. Docker Compose ignores both lines and uses its own Redis |
| `COOKIE_SECURE`, `TRUSTED_PROXIES` | Optional: the same as what `start.py` uses locally; Docker sets its own | As shown |
| `GATEWAY_URL`, `MYSTERY_URL`, `KITCHEN_URL`, `QUIZ_URL` | Optional: saves `set` lines in the manual windows | As shown |

**Leave these out of `.env`** even though `.env.example` lists them:

- `SITE_URL` and `SMTP_*`: Docker Compose reads them from `.env`, and its own values (`https://arcade.localhost`,
  the `mailpit` container) would be replaced. Locally, `start.py` sets `SITE_URL`, and reset mails go to Mailpit
  on `127.0.0.1:1025` by default.
- `ARCADE_MODE`, `ARCADE_DATA_DIR`, `LOG_DIR`, `CALL_LOG_PATH`, `NUXT_*`: the start scripts set them.
- `FAKE_LEAKY`: only for the attack tests.

A value set in `.env` also changes Docker for the names Docker reads (the `LLM_*` and `PRICE_*` settings and the
two secrets): with `LLM_PROVIDER=openai` here, `docker compose up` uses the real model too.

**Tidy a messy `.env`** (repeated names, empty lines, names the arcade does not read). This never prints a value
**[Executed]**:

```cmd
python scripts\tidy_env.py
```

It lists what it would change, by name only. Then run it with `--apply`: it saves the old file as `.env.bak`
(git-ignored), keeps the last non-empty value of each setting, and generates empty secrets. Restart the arcade
afterwards, and delete `.env.bak` once everything works, because it still holds your key.

### How the services share settings

| Setting | Who needs it | Where it comes from (automatic start) | Where it comes from (manual start) |
|---|---|---|---|
| `JWT_SECRET` | gateway | `.env`, otherwise generated into `data_runtime\dev_secrets.env` | `.env` (step 6) |
| `INTERNAL_SECRET` | gateway, mystery, kitchen, quiz | same as above | `.env` (step 6) |
| `LLM_PROVIDER`, `LLM_MODEL` | the three games | `.env`, default `fake`. `--practice` forces `fake` | `set` in each game window (section 4) |
| `MYSTERY_URL`, `KITCHEN_URL`, `QUIZ_URL` | gateway | `http://127.0.0.1:8301`, `:8302`, `:8303` | `set` in the gateway window |
| `GATEWAY_URL` | the three games (to send finished results) | `http://127.0.0.1:8300` | `set` in each game window |
| `NUXT_GATEWAY_URL` | web | `http://127.0.0.1:8300` | `set` in the web window |
| `DATABASE_URL` | gateway | `.env`, otherwise `sqlite:///.../data_runtime/gateway.db` | `set` in the gateway window, or `.env` |
| `ARCADE_DATA_DIR` | all Python services | `data_runtime\` | `set` in each Python window |
| `PYTHONPATH` | all Python services | the service folder, `shared\` and `harness\` | `set` in each Python window |

Precedence: a value set in the CMD window wins. `.env` fills only the settings that are still empty. The web app
never receives the secrets.

### One-time setup versus every day

| Once (or after a dependency change) | Every day |
|---|---|
| Install Python 3.12 and Node.js | Open CMD and `cd /d` into the project |
| `py -3.12 scripts\setup.py --build-web` | Section 3: `python scripts\start.py --practice` ... `python scripts\stop.py` |
| Create `.env` from the template (step 5) | or section 4: open the five windows |
| Secrets for the manual start (step 6) | Play at http://localhost:3100 |
| Optional PostgreSQL and Redis (step 7) | |
| Rebuild the web app after frontend changes: `py -3.12 scripts\setup.py --only web --build-web` | |

---

## 3. Automatic developer start

### 3.1 Start

1. **Where:** CMD in the project folder (`cd /d "C:\Projects\11_ai_arcade"`).
2. **Command** **[Executed; this is how the arcade was run throughout development]**:

   ```cmd
   python scripts\start.py --practice
   ```

   Any Python 3.11 or newer can run `start.py`. It uses only the standard library and starts each service with
   that service's own `.venv`. `py -3.12 scripts\start.py --practice` works too.
3. **Expected output:**

   ```text
   Starting the arcade (developer mode, fake model, web: built)...
   All services are up: gateway, mystery, kitchen, quiz, web.
   Database: SQLite (C:/Projects/11_ai_arcade/data_runtime/gateway.db). The developer setup uses PostgreSQL: ...
   Using the practice model (LLM_PROVIDER=fake): free, offline, canned answers.
   Open http://localhost:3100
   Logs: C:\Projects\11_ai_arcade\data_runtime\logs    Stop: python scripts/stop.py
   ```

   With PostgreSQL configured, the database line reads `Database: PostgreSQL, database 'arcade_dev' on
   localhost:5432`. Startup usually takes 10-30 seconds; the script waits up to 180.
4. **Which terminal stays open:** by default none. The services run detached, without windows, and keep running
   after you close CMD. Their process IDs are saved in `.arcade_pids.json`, and their output goes to
   `data_runtime\logs\<name>.out`. With `--foreground`, the CMD window must stay open, and **Ctrl+C** stops
   everything.
5. **Next:** 3.3, play.

### 3.2 Flags (`python scripts\start.py --help`) **[Executed: --help]**

| Flag | Default | Meaning |
|---|---|---|
| `--practice` | off | Force the practice model (`LLM_PROVIDER=fake`) whatever `.env` says. Recommended in this guide |
| `--mode developer` / `--mode player` | `developer` | `player` reads the Player settings and data folder instead of `.env` (section 5A) |
| `--web built` / `--web dev` | `built` if `web\.output\server\index.mjs` exists, else `dev` | `dev` runs the Nuxt dev server with hot reload |
| `--foreground` | off | Stay attached; Ctrl+C stops everything |
| `--https` | off | Also trust a local Caddy proxy in front (`caddy run --config Caddyfile`, then https://arcade.localhost) **[Inspected]** |
| `--timeout N` | `180` | Seconds to wait for every service to report healthy |

If the script prints `Cannot start:` with a list, nothing was started. Fix each line (section 6.5) and run it
again. Typical lines:

- `gateway/.venv is missing: run python scripts/setup.py`
- `The web app is not built: run python scripts/setup.py --build-web (or use --web dev)`
- `These ports are already in use: ... Is the arcade already running (python scripts/stop.py) or docker compose up?`
- `PostgreSQL is not answering on localhost:5432. Start it ...`

If it prints `The arcade is already running. Stop it first: python scripts/stop.py`, the previous start is still
up. Either use it, or stop it first.

### 3.3 Register, sign in, and open all three games

1. Open **http://localhost:3100** in your browser. Always use `localhost`, not `127.0.0.1`: sign-in cookies belong
   to one host name.
2. You land on the sign-in page. Click **Create account**. Enter:
   - an email address. Reserved test domains such as `.test` are rejected with a "bad email" error, so use a
     normal-looking address;
   - a username;
   - a password of at least 10 characters that is not common and is not your email or username. Type it twice.
3. Click **Create account**. The page creates the account and signs you in. You see the three game cards.
   Through the web app, creating an account returned 201 and signing in returned 200 **[Executed]**.
4. Open each game from its card:
   - **Midnight Mansion** (`/games/mystery`): walk the detective with **W A S D**, press **E** near a person or
     object, or click it.
   - **Fridge Wars** (`/games/kitchen`): walk the chef with **W A S D**, press **E** at the fridge, the recipe
     card or a station.
   - **Quiz Showdown** (`/games/quiz`): click the host to choose a topic, then answer with a click or the keys
     **1-4**.

   The **Help** button in each game's toolbar shows the controls again. Starting a quiz and a mystery case through
   the web app each returned 201 **[Executed]**.
5. Optional health check: open **http://localhost:3100/api/health**. Expected: JSON with `"status":"ok"`, each
   game `"available":true`, and `"model":{"provider":"fake","practice":true}`.

### 3.4 Stop and clean restart

- **Stop** **[Executed]**:

  ```cmd
  python scripts\stop.py
  ```

  Expected: `Stopped: web, gateway, mystery, kitchen, quiz` (the order may differ). It stops the web app first,
  then the gateway, then the games, and only the process IDs it recorded.
- **Clean restart:** stop, wait for the command to finish, then start again:

  ```cmd
  python scripts\stop.py
  ```

  ```cmd
  python scripts\start.py --practice
  ```

  A restart keeps your accounts, scores and game state, because they live in `data_runtime\` or in PostgreSQL.
- **After a frontend change**, rebuild the web app between the stop and the start:
  `py -3.12 scripts\setup.py --only web --build-web`. Or start with `--web dev` for hot reload.

> **Never run the automatic stack and the manual windows (section 4) at the same time.** They use the same ports.
> If you try, the second one fails with "ports already in use", or a manual window shows *"error while attempting
> to bind on address"*.

---

## 4. Manual start: one CMD window per service

Use this when you want to watch one service's output, or restart one service on its own.

### 4.1 Before you begin

1. **Stop the automatic stack**, from CMD in the project folder:

   ```cmd
   python scripts\stop.py
   ```

   Also close the Player app and stop Docker (`docker compose down`) if either is running.
2. **Check that the ports are free** **[Executed]**:

   ```cmd
   netstat -ano | findstr /R /C:":3100 .*LISTENING" /C:":830[0-3] .*LISTENING"
   ```

   Expected: **no output**. A line means something is still listening there; see "Port already in use" in
   section 6.5.
3. **Secrets:** section 2 step 6 must be done, so that `.env` holds `JWT_SECRET` and `INTERNAL_SECRET`. Without
   them, the gateway stops with `RuntimeError: JWT_SECRET is not set. Add it to .env`.
4. **Each window is independent.** A `set` command affects only the window you type it in. Paste the **whole
   block** into each new window, even the lines that look the same as in another window. If you close a window,
   its settings are gone, and you paste its block again next time.

Start order: **mystery → kitchen → quiz → gateway → web**. The games can start in any order. The gateway's health
report shows a game as unavailable until that game is up, and the web app shows "offline" until the gateway is up,
so this order means everything is green when you open the browser.

You can paste a whole block at once: CMD runs the lines one after another, and the last line keeps running.
`ROOT` is just a short name for the project folder inside that window.

### 4.2 Window 1: Midnight Mansion (mystery, port 8301)

Open a new CMD window (**Windows key + R**, `cmd`, **Enter**) and paste:

```cmd
set "ROOT=C:\Projects\11_ai_arcade"
cd /d "%ROOT%\mystery"
set "ARCADE_MODE=developer"
set "ARCADE_DATA_DIR=%ROOT%\data_runtime"
set "LLM_PROVIDER=fake"
set "LLM_MODEL=fake"
set "GATEWAY_URL=http://127.0.0.1:8300"
set "LOG_DIR=%ROOT%\data_runtime\logs"
set "CALL_LOG_PATH=%ROOT%\data_runtime\calls.jsonl"
set "PYTHONIOENCODING=utf-8"
set "PYTHONPATH=%ROOT%\mystery;%ROOT%\shared;%ROOT%\harness"
"%ROOT%\mystery\.venv\Scripts\python.exe" -m uvicorn main:app --no-proxy-headers --host 127.0.0.1 --port 8301
```

- **Working directory:** `mystery\`. The ASGI app is the object `app` in `mystery\main.py`, so the target is
  `main:app` (checked in the source, line 52).
- **PYTHONPATH:** three folders separated by semicolons: the service itself, `shared\` (imported as `arcade`,
  `recorder`, and so on) and `harness\` (imported as `guard`).
- **Success looks like** **[Executed on spare ports]**:

  ```text
  INFO:     Application startup complete.
  INFO:     Uvicorn running on http://127.0.0.1:8301 (Press CTRL+C to quit)
  ```

- **Health check** (browser or a second CMD window): http://127.0.0.1:8301/health. Expected:
  `{"status":"ok","game":"mystery","provider":"fake","model":"fake"}`.
- **API docs:** turned off on purpose (`docs_url=None, redoc_url=None, openapi_url=None` in `shared/service.py`).
  `/docs` returns 404 **[Executed]**. Do not turn them back on; use the read-only viewer in 4.9 instead.
- **Stop:** click the window and press **Ctrl+C** once. Wait for `Finished server process`. The window stays open
  for the next start.
- **Next:** window 2.

### 4.3 Window 2: Fridge Wars (kitchen, port 8302)

New CMD window:

```cmd
set "ROOT=C:\Projects\11_ai_arcade"
cd /d "%ROOT%\kitchen"
set "ARCADE_MODE=developer"
set "ARCADE_DATA_DIR=%ROOT%\data_runtime"
set "LLM_PROVIDER=fake"
set "LLM_MODEL=fake"
set "GATEWAY_URL=http://127.0.0.1:8300"
set "LOG_DIR=%ROOT%\data_runtime\logs"
set "CALL_LOG_PATH=%ROOT%\data_runtime\calls.jsonl"
set "PYTHONIOENCODING=utf-8"
set "PYTHONPATH=%ROOT%\kitchen;%ROOT%\shared;%ROOT%\harness"
"%ROOT%\kitchen\.venv\Scripts\python.exe" -m uvicorn main:app --no-proxy-headers --host 127.0.0.1 --port 8302
```

- **ASGI target:** `main:app` in `kitchen\main.py` (line 36).
- **Success:** `Uvicorn running on http://127.0.0.1:8302 (Press CTRL+C to quit)` **[Executed on spare ports]**.
  CrewAI is large, so the first start can take longer than the others.
- **Health:** http://127.0.0.1:8302/health → `{"status":"ok","game":"kitchen","provider":"fake","model":"fake"}`.
- **API docs:** off (404).
- **Stop:** **Ctrl+C** in this window.
- **Next:** window 3.

### 4.4 Window 3: Quiz Showdown (quiz, port 8303)

New CMD window:

```cmd
set "ROOT=C:\Projects\11_ai_arcade"
cd /d "%ROOT%\quiz"
set "ARCADE_MODE=developer"
set "ARCADE_DATA_DIR=%ROOT%\data_runtime"
set "LLM_PROVIDER=fake"
set "LLM_MODEL=fake"
set "GATEWAY_URL=http://127.0.0.1:8300"
set "LOG_DIR=%ROOT%\data_runtime\logs"
set "CALL_LOG_PATH=%ROOT%\data_runtime\calls.jsonl"
set "PYTHONIOENCODING=utf-8"
set "PYTHONPATH=%ROOT%\quiz;%ROOT%\shared;%ROOT%\harness"
"%ROOT%\quiz\.venv\Scripts\python.exe" -m uvicorn main:app --no-proxy-headers --host 127.0.0.1 --port 8303
```

- **ASGI target:** `main:app` in `quiz\main.py` (line 46).
- **Success:** `Uvicorn running on http://127.0.0.1:8303 (Press CTRL+C to quit)` **[Executed on spare ports]**.
- **Health:** http://127.0.0.1:8303/health → `{"status":"ok","game":"quiz","provider":"fake","model":"fake"}`.
- **API docs:** off (404).
- **Stop:** **Ctrl+C** in this window.
- **Next:** window 4.

### 4.5 Window 4: Gateway (port 8300)

New CMD window:

```cmd
set "ROOT=C:\Projects\11_ai_arcade"
cd /d "%ROOT%\gateway"
if not exist "%ROOT%\data_runtime" mkdir "%ROOT%\data_runtime"
set "ARCADE_MODE=developer"
set "ARCADE_DATA_DIR=%ROOT%\data_runtime"
set "DATABASE_URL=sqlite:///C:/Projects/11_ai_arcade/data_runtime/gateway.db"
set "MYSTERY_URL=http://127.0.0.1:8301"
set "KITCHEN_URL=http://127.0.0.1:8302"
set "QUIZ_URL=http://127.0.0.1:8303"
set "TRUSTED_PROXIES=127.0.0.1,::1"
set "SITE_URL=http://localhost:3100"
set "LOG_DIR=%ROOT%\data_runtime\logs"
set "PYTHONIOENCODING=utf-8"
set "PYTHONPATH=%ROOT%\gateway;%ROOT%\shared;%ROOT%\harness"
"%ROOT%\gateway\.venv\Scripts\python.exe" -m uvicorn main:app --no-proxy-headers --host 127.0.0.1 --port 8300
```

- **Why the `mkdir` line:** SQLite cannot create a missing folder. In a fresh clone, `data_runtime\` does not
  exist until something creates it. Without that line, the gateway fails with `sqlite3.OperationalError: unable to
  open database file` (seen during testing).
- **`DATABASE_URL`:** this is the same SQLite file that the automatic start uses, so your accounts are the same
  with both methods. Write it with **forward slashes** after `sqlite:///`, and change it if your project folder is
  not `C:\Projects\11_ai_arcade`. If you use PostgreSQL through `.env` (section 2 step 7), **leave out** the
  `set "DATABASE_URL=..."` line: a value set in the window wins over `.env`.
- **ASGI target:** `main:app` in `gateway\main.py`
  (`app = FastAPI(title="AI Arcade gateway", docs_url=None, ...)`, line 85).
- **Success** **[Executed on spare ports]**:
  `Application startup complete.` and `Uvicorn running on http://127.0.0.1:8300 (Press CTRL+C to quit)`.
- **Health:** http://127.0.0.1:8300/health (also `/api/health`). Expected: `"status":"ok"`, `"database":true`,
  `"rate_limiter":{"backend":"memory","available":true}`, and every game `"available":true`. A game that shows
  `false` is not running: check its window.
- **API docs:** off (404) **[Executed]**.
- **Stop:** **Ctrl+C** in this window.
- **Next:** window 5.

### 4.6 Window 5: Web app (port 3100)

Pick **one** of the two options.

**Option A: the built web app** (the same as the automatic start's default; needs `web\.output`, made by
`setup.py --build-web`). New CMD window:

```cmd
set "ROOT=C:\Projects\11_ai_arcade"
cd /d "%ROOT%\web"
set "NUXT_GATEWAY_URL=http://127.0.0.1:8300"
set "NUXT_TRUSTED_PROXIES="
set "HOST=127.0.0.1"
set "PORT=3100"
set "NITRO_HOST=127.0.0.1"
set "NITRO_PORT=3100"
node .output\server\index.mjs
```

- **Success** **[Executed on spare ports]**: `Listening on http://127.0.0.1:3100`.

**Option B: the development server with hot reload** (no build needed; changes to `web\app` show at once). New
CMD window:

```cmd
set "ROOT=C:\Projects\11_ai_arcade"
cd /d "%ROOT%\web"
set "NUXT_GATEWAY_URL=http://127.0.0.1:8300"
set "NUXT_TRUSTED_PROXIES="
node node_modules\@nuxt\cli\bin\nuxi.mjs dev --port 3100 --host 127.0.0.1
```

- **Success** **[Inspected]**: Nuxt prints a local address on port 3100 after it compiles. The first compile takes
  a while.
- This is the same command as the `dev` script in `web\package.json`. Calling `node` directly avoids npm's `.cmd`
  wrapper, which breaks on folder names that contain `&`.

For both options:

- **Health:** http://localhost:3100/api/health → the gateway's JSON, passed through the web app. A **503** means
  the web app is up but cannot reach the gateway: check window 4.
- **Stop:** **Ctrl+C** in this window. If CMD asks `Terminate batch job (Y/N)?`, type `Y` and press **Enter**.
- **Next:** open **http://localhost:3100** and follow section 3.3 to register, sign in and play.

### 4.7 Gameplay versus diagnostics

- **Play only through http://localhost:3100.** The web app adds your sign-in cookie, and the gateway checks it.
  The service ports 8300-8303 are for health checks only.
- On the game ports (8301-8303), every game route needs the internal secret that only the gateway sends. A
  request from your browser or `curl` gets **403** `Only the gateway may call this.`, which is correct. For
  example, http://127.0.0.1:8303/internal/calls returned 403 **[Executed]**.
- On the gateway (8300), game and account routes need a sign-in cookie, so you get **401** without one. That is
  also correct.
- Do not add the secret header to browser tools, and do not turn off these checks to "make it work". Use the
  health URLs and the log windows instead.
- Command-line health check from any CMD window (`curl.exe` comes with Windows 10 and 11) **[Executed]**:

  ```cmd
  curl -s http://127.0.0.1:8300/health
  ```

### 4.8 Stopping the manual stack

Press **Ctrl+C** in each window, in this order: web, gateway, quiz, kitchen, mystery. `scripts\stop.py` does
**not** stop manual windows, because it only knows the process IDs that `start.py` recorded. Before you use the
automatic start again, check that the ports are free (the `netstat` command in 4.1).

### 4.9 Reading the FastAPI docs (Swagger) safely

The running services keep `/docs`, `/redoc` and `/openapi.json` switched off. To read the docs, run the read-only
viewer for one service in its own CMD window. It imports the same app, serves only the docs pages on a separate
port, and never reads `.env` or touches your data **[Executed: gateway viewed in a browser; all four list their
endpoints]**:

```cmd
cd /d "C:\Projects\11_ai_arcade"
"C:\Projects\11_ai_arcade\gateway\.venv\Scripts\python.exe" scripts\api_docs.py gateway
```

- **Expected:** `Read-only docs for gateway: http://127.0.0.1:8390/docs  (ReDoc: /redoc)   Ctrl+C stops it.`
  Open **http://127.0.0.1:8390/docs**.
- The games use their own Python and port. Replace both `gateway` words in the command with the game:
  `mystery` → http://127.0.0.1:8391/docs, `kitchen` → http://127.0.0.1:8392/docs, `quiz` →
  http://127.0.0.1:8393/docs.
- **Endpoint list in the window only:** add `--print` to the command.
- **"Try it out" is off.** Real calls need the sign-in cookie (gateway) or the internal secret (games), so play and
  test through http://localhost:3100.
- **Stop:** **Ctrl+C** in that window.

---

## 5. Player instructions

### 5A. Source player mode (from the repository)

This runs the arcade **the way the Player app does**:

- settings come from the Player settings file, not `.env`;
- data lives in `%LOCALAPPDATA%\AIArcade` instead of `data_runtime\`;
- the practice model is used unless the player chose another one;
- **Forgot password** is off unless an email server was set up.

It uses the developer environments, so section 2 steps 1-4 must be done first, including `--build-web`.

There are two ways. Choose one.

#### A1. With the launcher window **[Inspected; `--help` Executed]**

1. **Where:** CMD in the project folder. **Stop any other arcade first:** `python scripts\stop.py`.
2. **Command:**

   ```cmd
   "C:\Projects\11_ai_arcade\.venv\Scripts\python.exe" scripts\player_launcher.py
   ```

3. **Expected:** a small **AI Arcade** window opens. On the first run, a **Model settings** pop-up follows.
   - Under **Model provider**, choose **Practice model (offline, free)**.
   - Leave the other fields empty, including the optional "Forgot-password email".
   - **Test key** is not needed for the practice model; it makes no request when the practice model is chosen.
   - Click **Save and start**.
4. The window shows *"Starting the games..."*. When everything is up, your browser opens http://localhost:3100.
   Then register and play as in section 3.3.
5. **Stop:** click **Quit** in the AI Arcade window, or close it. Every service stops with it.
6. **Change settings later:** run the same command with `--settings`, or click **Model settings** in the window.

#### A2. In the terminal only **[Inspected]**

```cmd
"C:\Projects\11_ai_arcade\.venv\Scripts\python.exe" scripts\player_launcher.py --headless
```

- On the first run, it asks `Choose the model provider:` and lists 7 options. Type **7** (Practice model) and
  press **Enter**.
- At `Set up email for 'Forgot password'? [y/N]:` press **Enter** (no).
- Expected: `AI Arcade is running: http://localhost:3100  (Ctrl+C to stop)`.
- **Stop:** **Ctrl+C** in that window. Keep the window open while you play.

#### A3. Through `start.py` **[Inspected]**

```cmd
python scripts\start.py --mode player
```

This starts the same five programs with the Player settings and data folder, in the background. If no Player
settings file exists, it uses the practice model. Stop it with `python scripts\stop.py`.

**Where the data is:** `%LOCALAPPDATA%\AIArcade` holds `gateway.db` (accounts and scores), `player_settings.json`
(the settings, readable only by you), `logs\` and the game files. It is the **same folder that the packaged Player
uses**, so source player mode and an installed Player share accounts. Do not open `player_settings.json` or
`gateway.db`, and do not send them to anyone.

### 5B. The packaged Player

#### What the artifact is

`scripts\build_player.py` (with `installer\ai_arcade.iss`) produces:

| File | What it is |
|---|---|
| `AI-Arcade-Setup-<version>.exe` | A per-user Windows installer (Inno Setup). It installs into `%LOCALAPPDATA%\Programs\AI Arcade`, needs no administrator rights, and adds a Start-menu entry and an optional desktop shortcut |
| `ai-arcade-player-windows-x64.zip` | The same program as a zip, for PCs where installers are not allowed. Extract it and double-click `Start AI Arcade.cmd` |
| `ai-arcade-player-windows-x64\` | The unpacked folder that both are made from |

The bundle **does contain its own runtimes**. `runtime\python\` is a Python 3.12 runtime, `runtime\node\node.exe`
is Node.js, and each service's packages sit in `app\<service>\_deps\` (checked by listing a built bundle). So a
player needs **no Python, no Node.js and no Docker**. The bundle never contains `.env`, databases, keys, logs or
Player settings: the build ends with an audit that fails if any of them slipped in.

#### Is it available?

- **There is no download link.** The repository has no Git remote configured, and no release has been published.
  `.github/workflows/release-player.yml` would build the zips when a `v*` tag is pushed, but that has not
  happened. **The packaged Player is unavailable for download.**
- A local build was made on the machine used for this guide on 2026-12-04 (see [RUNNING.md](../RUNNING.md) part C).
  It was built **before** the later 3D work (stages 22-29: in-scene play, walking, no fullscreen), so it is out of
  date. Build a fresh one with the steps below, or use source player mode (5A).

#### Build it yourself

Do this on the developer machine, after the developer setup (section 2) is done. You need Python **3.12** and
Node.js 22 or newer. Inno Setup is optional, for the `.exe`.

1. **Stop any running arcade.** Where: CMD in the project folder.

   ```cmd
   python scripts\stop.py
   ```

2. **Dry run.** It checks the sources and prints the plan; it copies and installs nothing **[Executed]**:

   ```cmd
   py -3.12 scripts\build_player.py --dry-run
   ```

   Expected: `Player bundle for windows-x64: ...`, a numbered list of steps, then `Dry run: sources look complete;
   nothing was copied or installed.`. If it prints `Cannot build:`, fix each line, for example `node is not on
   PATH`.
3. **Optional:** install Inno Setup, so the build also makes the installer. Run this yourself; it installs a
   program:

   ```cmd
   winget install JRSoftware.InnoSetup
   ```

4. **Real build** **[Not run for this guide; the earlier build on 2026-12-04 is recorded in RUNNING.md part C]**.
   Put the output outside OneDrive, so OneDrive does not sync about 1.5 GB of files:

   ```cmd
   py -3.12 scripts\build_player.py --dist "C:\AIArcadeBuild"
   ```

   - It rebuilds the web app, copies the Python 3.12 runtime and `node.exe`, installs every service's packages,
     audits the result, makes the zip, and with Inno Setup also makes `AI-Arcade-Setup-1.0.0.exe`. The earlier
     build took about 25 minutes.
   - Expected last line: `Done: C:\AIArcadeBuild\ai-arcade-player-windows-x64`, with `Installer: ...` and
     `Archive: ...` lines before it.
   - Useful flags: `--version 1.2.0` (the installer's version), `--no-installer`, `--no-archive`,
     `--skip-web-build` (reuse the existing `web\.output`), and `--installer-only` (remake only the `.exe` from a
     bundle that is already built; it is audited again first).

#### Install and first launch **[the earlier build was checked with a silent install; the wizard was not clicked through by hand]**

1. Double-click `AI-Arcade-Setup-<version>.exe`. If Windows shows **"Windows protected your PC"**, click **More
   info**, then **Run anyway**. The installer is not code-signed.
2. No administrator prompt appears. Click **Next**, tick the desktop shortcut if you want one, click **Install**,
   leave **Start AI Arcade now** ticked, and click **Finish**.
3. The **AI Arcade** window opens, then the **Model settings** pop-up. Choose **Practice model (offline, free)**,
   leave everything else empty, and click **Save and start**.
4. After 10-30 seconds the browser opens **http://localhost:3100**. Click **Create account**, then play (section
   3.3, step 2 onward).

With the zip instead: extract it to a normal folder such as `C:\AIArcade`, then double-click
`Start AI Arcade.cmd` inside `ai-arcade-player-windows-x64` **[Untested by double-click]**.

#### Display preferences

- The arcade has **no fullscreen or windowed setting**. The app's own fullscreen mode was removed (Decision 122).
  For fullscreen, use your browser's own **F11**, and press **F11** again to leave.
- In each game, **Settings** in the toolbar has **Quality** (Low, Medium, High), **Motion** (System setting,
  Reduced, Full), **Sound effects** and **Volume**. They are saved in your browser, not on the server, and changing
  them never affects a game in progress.

#### Data, safe shutdown and updates

| Task | How |
|---|---|
| Stop safely | Click **Quit** in the AI Arcade window, or close the window. Every service stops |
| Play again | Open **AI Arcade** from the Start menu or the desktop. No settings pop-up after the first time |
| Change the model | **Model settings** in the AI Arcade window. For this guide, keep **Practice model** |
| Update | Quit AI Arcade, then run the newer `AI-Arcade-Setup-<version>.exe`. It installs over the old one, and your data stays |
| Uninstall | **Settings > Apps > Installed apps > AI Arcade > Uninstall**. The app folder is removed. Your data in `%LOCALAPPDATA%\AIArcade` is kept |
| Find your data | Paste `%LOCALAPPDATA%\AIArcade` into the File Explorer address bar. Back it up by copying the folder while the arcade is closed |
| Forgot password | Off in the Player unless an email server is set in **Model settings**. The sign-in page then says *"Password reset is off"*. Write your password down somewhere safe |

---

## 6. Support

### 6.1 Addresses and ports

| What | Address | Port | Open in a browser? |
|---|---|---|---|
| The arcade (play here) | http://localhost:3100 | 3100 | **Yes** |
| Arcade health through the web app | http://localhost:3100/api/health | 3100 | Yes |
| Gateway health | http://127.0.0.1:8300/health (or `/api/health`) | 8300 | For diagnostics |
| Midnight Mansion health | http://127.0.0.1:8301/health | 8301 | For diagnostics |
| Fridge Wars health | http://127.0.0.1:8302/health | 8302 | For diagnostics |
| Quiz Showdown health | http://127.0.0.1:8303/health | 8303 | For diagnostics |
| FastAPI `/docs`, `/redoc`, `/openapi.json` | on every service | | No: turned off on purpose (404) |
| Read-only API docs (section 4.9) | http://127.0.0.1:8390/docs (gateway); 8391 mystery, 8392 kitchen, 8393 quiz | 8390-8393 | Yes, while `scripts\api_docs.py` runs |
| HTTPS through Caddy (Docker or `--https`) | https://arcade.localhost | 443 | Optional |
| Mailpit (Docker only; password-reset mails) | http://localhost:8025 | 8025 | Optional |

Pick one host name and keep it: **`localhost`** for the arcade. The servers listen on `127.0.0.1`, which
`localhost` reaches, but cookies set on `localhost` are not sent to `127.0.0.1`.

### 6.2 Checklist for every later run

1. Open CMD and run `cd /d "C:\Projects\11_ai_arcade"`.
2. Is another arcade running? Run `python scripts\stop.py`, close the Player app, and close any manual windows.
3. Did you pull new code? If a `requirements.txt` or `web\package.json` changed, run
   `py -3.12 scripts\setup.py --build-web`. If only `web\app` changed, run
   `py -3.12 scripts\setup.py --only web --build-web`.
4. Start: `python scripts\start.py --practice` (or the five manual windows).
5. Open http://localhost:3100 and sign in.
6. When you finish: `python scripts\stop.py` (or Ctrl+C in each manual window).

### 6.3 Ways to stop

| You started with... | Stop with |
|---|---|
| `python scripts\start.py` (background) | `python scripts\stop.py` |
| `python scripts\start.py --foreground` | **Ctrl+C** in that window |
| Manual windows (section 4) | **Ctrl+C** in each window (`stop.py` does not see them) |
| `player_launcher.py` or the installed Player | **Quit**, or close the AI Arcade window |
| `player_launcher.py --headless` | **Ctrl+C** in that window |
| `docker compose up` | **Ctrl+C**, then `docker compose down` |

### 6.4 Optional: Docker **[Inspected]**

`docker-compose.yml` runs the whole stack in containers: PostgreSQL 16, Redis 7, Mailpit, the gateway, the three
games, the web app and Caddy for HTTPS. It needs no `.env`: a `secrets-init` service generates the secrets into a
Docker volume, and the model defaults to the practice model.

1. Stop every other arcade: `python scripts\stop.py`.
2. Where: CMD in the project folder.

   ```cmd
   docker compose up --build
   ```

   The first run builds the images, which takes several minutes. Keep this window open.
3. Open https://arcade.localhost (the browser warns until you trust Caddy's local certificate; see
   [SECURITY.md](../SECURITY.md)) or http://localhost:3100. Reset mails appear at http://localhost:8025.
4. Stop: **Ctrl+C**, then:

   ```cmd
   docker compose down
   ```

   Do **not** add `-v`: that deletes the Docker database and the secrets volumes, which means every Docker
   account and score. If port 80 or 443 is taken, run `set "ARCADE_HTTP_PORT=8080"` and
   `set "ARCADE_HTTPS_PORT=8443"` in the same window before `docker compose up`.

### 6.5 Troubleshooting

Each row: **symptom → check → fix**.

#### Ports

| Symptom | Check | Fix |
|---|---|---|
| `These ports are already in use: ...`, or a manual window shows `[Errno 10048] error while attempting to bind on address` | `netstat -ano \| findstr /R /C:":3100 .*LISTENING" /C:":830[0-3] .*LISTENING"`. The last column is the process ID. To see its name: `tasklist /FI "PID eq 12345"`, using that number instead of 12345 | It is almost always another copy of the arcade. Run `python scripts\stop.py`, close the AI Arcade Player window, press Ctrl+C in manual windows, and run `docker compose down`. **Do not end a process you do not recognise.** If another program owns the port, close that program normally |
| `The arcade is already running. Stop it first` | `.arcade_pids.json` lists live processes | Run `python scripts\stop.py`, then start again |

#### Executables, modules, interpreter and folder

| Symptom | Check | Fix |
|---|---|---|
| `'python' is not recognized` or `'py' is not recognized` | `py -0p` | Install Python 3.12 from python.org with "Add python.exe to PATH" ticked, then reopen CMD |
| `'node' is not recognized` | `node --version` | Install the Node.js LTS (22 or newer), then **reopen CMD** |
| `The system cannot find the path specified` when running `.venv\Scripts\python.exe` | `dir "C:\Projects\11_ai_arcade\gateway\.venv\Scripts\python.exe"` | Run `py -3.12 scripts\setup.py`. Check that the path in `ROOT` is your real project folder |
| `No module named uvicorn` or `No module named fastapi` | Did you type `python -m uvicorn` instead of the full `.venv` path? | Use `"%ROOT%\<service>\.venv\Scripts\python.exe"`: the global Python does not have the service's packages |
| `ModuleNotFoundError: No module named 'arcade'` (or `'guard'`, `'recorder'`) | `echo %PYTHONPATH%` in that window | Paste the window's whole block again. `PYTHONPATH` must list the service, `shared` and `harness`, separated by semicolons |
| `Error loading ASGI app. Could not import module "main"` | `cd` shows the current folder | The window must be in the service's own folder (`cd /d "%ROOT%\quiz"`, and so on). The target is always `main:app` |
| Setup fails while installing CrewAI or Google ADK | The Python version in the first lines of setup output | Use `py -3.12 scripts\setup.py ...`. Newer Pythons may not have packages for the pinned frameworks |
| `npm` fails with odd errors in a folder whose name contains `&` | The folder name | Use the repository's commands (`scripts\setup.py`, or `node node_modules\@nuxt\cli\bin\nuxi.mjs ...`), which avoid npm's `.cmd` wrapper |
| `The web app is not built` | `dir web\.output\server\index.mjs` | `py -3.12 scripts\setup.py --only web --build-web`, or start with `--web dev` |

#### Settings and secrets

| Symptom | Check | Fix |
|---|---|---|
| Gateway stops with `RuntimeError: JWT_SECRET is not set. Add it to .env` (or `INTERNAL_SECRET`) | Did you do section 2 step 6? (Do not print `.env` to check) | Do step 6, then start the window again. The automatic start does not need it |
| `JWT_SECRET must be at least 32 bytes` | The value is too short | Make a new one with the step 6 command (64 characters) |
| `RuntimeError: DATABASE_URL is not set` in the gateway window | The `set "DATABASE_URL=..."` line is missing | Paste the gateway block again |
| Games say `"provider":"..."` but not `fake` | `LLM_PROVIDER` in that window or `.env` | Use `--practice` (automatic) or `set "LLM_PROVIDER=fake"` (manual) |

#### Database and Redis

| Symptom | Check | Fix |
|---|---|---|
| `sqlite3.OperationalError: unable to open database file` | Does `data_runtime\` exist? Is the `DATABASE_URL` path right, with forward slashes? | Keep the `if not exist ... mkdir` line in the gateway block, and correct the path |
| `PostgreSQL is not answering on localhost:5432` | `sc query state= all \| findstr /I postgresql` | Start the service: **Services**, then `postgresql-x64-<version>`, then **Start**. Or clear the `DATABASE_URL` line in `.env` to use SQLite. SQLite has **separate** accounts; your PostgreSQL data stays where it is |
| `password authentication failed` (gateway log) | The login in `DATABASE_URL` | Correct the password in `.env` in Notepad. Do not paste it anywhere else |
| Health shows `"rate_limiter":{"backend":"redis","available":false}` | Is Redis running on the `REDIS_URL` port? | Start Redis, or leave `REDIS_URL` empty to use in-memory limits |

#### Web app and sign-in

| Symptom | Check | Fix |
|---|---|---|
| http://localhost:3100/api/health returns **502** or **503**, or the home page cannot load data | http://127.0.0.1:8300/health | The gateway is down or still starting: look at its window, or `data_runtime\logs\gateway.out` for the automatic start. In manual mode, check `NUXT_GATEWAY_URL` in the web window |
| A game shows *"... is offline right now"* | That game's `/health` URL | Start or restart that game's window (or `stop.py` and `start.py`), then click **Check again** |
| Create account says the email is not valid | The email domain | Reserved domains such as `.test` and `.invalid` are refused. Use a normal address |
| Create account refuses the password | The message on the page | At least 10 characters, not common, and not your email or username |
| Signed in, but the next page says you are signed out | The address bar | Use **http://localhost:3100** everywhere, not `127.0.0.1:3100`. Allow cookies for localhost |
| `Too many tries. Try again in N seconds.` after failed sign-ins | The number of seconds in the message | Wait that long (5 failures per 15 minutes per address and email). Do not turn off rate limits |

#### Graphics and password reset

| Symptom | Check | Fix |
|---|---|---|
| *"The 3D stage stopped"* or a blank stage | Open `edge://gpu` or `chrome://gpu` and look for "WebGL: Hardware accelerated" | Click **Retry 3D**. Set **Settings > Quality > Low**. Close other tabs that use 3D. Turn on "Use graphics acceleration when available" in the browser's system settings. Update the browser and graphics driver. Your game is safe on the server |
| Walking does not respond | Is a card or dialog open? Is the cursor in a text box? | Close the card (Escape), click the 3D stage, then use W A S D |
| *"Password reset is off"* on the sign-in page | `/api/health` shows `"password_reset":false` | Expected in the Player without email settings. Add an email server under **Model settings** if needed. In developer mode, reset mails go to `127.0.0.1:1025`: run Mailpit (included in the Docker stack) to receive them |

#### Things never to do

- Do not delete `data_runtime\`, `%LOCALAPPDATA%\AIArcade`, `gateway.db` or a PostgreSQL database to "fix" a
  start problem. They hold accounts and scores. A start problem is almost always a port, a path or a missing
  setting.
- Do not run `docker compose down -v` unless you mean to delete the Docker data.
- Do not turn off the internal secret, sign-in checks, rate limits or the disabled API docs.
- Do not end processes you did not start. `scripts\stop.py` stops only the processes it recorded.
- Do not print, paste or commit `.env`, `player_settings.json`, keys or databases.

---

## 7. How this guide was checked

### 7.1 What was run (Windows 11, 2026-12-04, practice model only)

| Command or check | Result | Label |
|---|---|---|
| `py -0p`, `node --version`, `git --version`, `docker --version` | Python 3.14 (default), 3.13 and 3.12 installed; Node v26.14.0; Git 2.56; Docker 29.9 | Executed |
| `python scripts\setup.py --help`, `python scripts\start.py --help`, `player_launcher.py --help`, `py -3.12 scripts\build_player.py --help` | Flags exactly as documented here | Executed |
| `py -3.12 scripts\build_player.py --dry-run --skip-web-build --no-installer --no-archive --dist <scratch folder>` | 11-step plan; `Dry run: sources look complete` | Executed |
| The five-environment `for` loop, `dir /b arcade.json`, `curl -s .../health`, `netstat ... findstr`, `if exist .env ... copy` (in a scratch folder), `set "PYTHONPATH=..."` | Ran in `cmd.exe`; output as described | Executed |
| The automatic stack (`start.py --practice`, `stop.py`), as used throughout development | All four `/health` URLs and `localhost:3100/api/health` returned 200; `/docs` 404; `/internal/calls` without the secret 403 | Executed |
| The manual window blocks, on spare ports (8310-8313 and 3110), in an isolated data folder, with test secrets set in each window instead of `.env` | All four services and the built web app came up; register 201, sign-in 200, start quiz 201, start mystery 201, game pages 200; gateway failed until the data folder existed (hence the `mkdir` line) | Executed (ports and data folder changed; then stopped) |
| Reading secrets from `.env` in manual windows | `shared/arcade.py` loads `.env` without overriding window values | Inspected |
| `--web dev` (Nuxt dev server), `--https`, `--mode player`, `player_launcher.py` window and `--headless` | | Inspected |
| `clip` secret generation | | Untested |
| Full `build_player.py` build, `Setup.exe` wizard by hand, double-clicking `Start AI Arcade.cmd` | Earlier build and silent install recorded in RUNNING.md part C, before stages 22-29 | Not run for this guide |
| Docker compose | | Inspected |

No real AI model was called and no Test Key request was made. `.env`, Player settings and databases were not
opened.

### 7.2 Sources behind these instructions

- `scripts/setup.py`: environments, npm through `node`, `--build-web`, `--only`, `--python`.
- `scripts/start.py`, `scripts/stop.py`, `scripts/arcade_runner.py`: ports, `127.0.0.1` binding, per-service
  `PYTHONPATH`, the uvicorn command (`-m uvicorn main:app --no-proxy-headers --host 127.0.0.1 --port N`), web
  commands and `HOST`/`PORT`/`NITRO_*`, the environment each service gets, generated secrets, the PID file, and the
  health wait.
- `gateway/main.py` (line 85), `mystery/main.py` (52), `kitchen/main.py` (36), `quiz/main.py` (46),
  `shared/service.py`: the `app` objects, disabled docs, `/health`, and the internal-secret protection.
- `shared/arcade.py`: `.env` loading (developer mode only), required settings, data folder, password-reset rule.
- `gateway/config.py`, `gateway/security.py`, `gateway/db.py`, `gateway/limits.py`, `gateway/mailer.py`: the
  32-byte JWT minimum, `DATABASE_URL`, Redis or memory, and the Mailpit default.
- `web/package.json`, `web/package-lock.json`, `web/nuxt.config.ts`: scripts, `node >=22`, `NUXT_GATEWAY_URL`.
- `scripts/player_launcher.py`, `scripts/player_settings.py`, `scripts/build_player.py`,
  `installer/ai_arcade.iss`: the Player window, providers, data folder, bundle contents, audit and installer.
- `docker-compose.yml`, `arcade.json`, `RUNNING.md`, `README.md`, `DEVELOPING.md`.

### 7.3 Missing or broken prerequisites found

1. **No downloadable Player.** No Git remote and no published release. The only local build predates stages 22-29.
   Build it yourself (5B) or use source player mode (5A).
2. **A manual gateway on a fresh clone** fails with `unable to open database file` until `data_runtime\` exists.
   The gateway block creates it.
3. **The default Python on the test machine was 3.14.** Use `py -3.12` for setup and builds.
4. **Reserved email domains** (for example `.test`) are refused at registration. This is correct behaviour, not a
   bug.
