# Running the AI Arcade: step by step

Two ways to run the arcade:

- **Part A, Player.** Someone who just wants to play. They download one zip and need nothing else installed.
- **Part B, Developer.** Someone working on the code. They run it from this repository.

Both use the same ports: 3100 (the web page) and 8300-8303 (the gateway and the three games). **Only one copy can
run at a time.** Stop the developer arcade (`python scripts/stop.py`) before you open the Player app, and close the
Player app before you run `scripts/start.py` or Docker.

---

## Part A: Player (Windows)

### A1. Get the app

| Where it comes from | What to do |
|---|---|
| A GitHub Release (normal players) | Open the repository's **Releases** page and download `ai-arcade-player-windows-x64.zip` |
| You built it yourself (part A7) | Use `ai-arcade-player-windows-x64.zip`, or the folder of the same name, from the build output folder |

### A2. Install

1. Right-click the zip and choose **Extract All...**.
2. Extract it to a permanent place. A short path with no `&` works best, for example
   `C:\Users\<you>\AI Arcade`.
3. Open the folder. You should see:

   | Item | What it is |
   |---|---|
   | `Start AI Arcade.cmd` | **The file you double-click** (or `AI Arcade.exe` if the build had PyInstaller) |
   | `bundle.json` | Tells the launcher where everything is. Do not edit it |
   | `runtime\python`, `runtime\node` | The Python 3.12 and Node.js the app runs on (nothing is installed on your PC) |
   | `app\...` | The games, the gateway, the web pages and the launcher |

4. Optional: right-click `Start AI Arcade.cmd`, choose **Show more options**, then **Send to > Desktop (create
   shortcut)**.

### A3. Before the first start

You need one of these:

- an **API key** from OpenAI, Anthropic, Google Gemini or OpenRouter (you pay that provider per use);
- **Ollama** running on your computer (`ollama serve`, then `ollama pull llama3.2`), which is free and needs no key;
- or nothing at all, if you choose the **practice model**. It is free and offline, but its answers are canned.

### A4. First start: the settings window

1. Double-click **Start AI Arcade.cmd**. Windows may show *"Windows protected your PC"* the first time; click
   **More info**, then **Run anyway**. This happens because the app is not code-signed.
2. The **AI Arcade** window opens, followed by the **Model settings** pop-up:

   | Field | Example |
   |---|---|
   | Model provider | `OpenAI` |
   | Model name | `gpt-4o-mini` (the bare name, no `openai/` in front) |
   | API key | paste your key; it stays hidden |
   | Base URL | leave empty (needed only for Ollama, OpenRouter or your own server) |
   | Forgot-password email | optional: an email address and an **app password** |

3. Click **Test key**. Wait for **Connection verified!**. If you see an error, the Troubleshooting table in
   README.md says what it means.
4. Click **Save and start**. The window shows *Starting...* for 10-30 seconds while the four services and the web
   server start.
5. Your browser opens **http://localhost:3100**. If it does not, open that address yourself.

### A5. Play

1. Click **Create account**. Enter an email, a username and a password of at least 10 characters (it must not be
   common, and must not be your email or username).
2. You are signed in and see the three games: **Midnight Mansion**, **Fridge Wars** and **Quiz Showdown**.
3. Each game has its own leaderboard, which shows usernames and Game IDs (`TQ-...`), never emails.
4. **To stop:** close the AI Arcade window, or click **Quit**. Every game stops with it.

### A6. Next time, changing the model, updating

| I want to... | Do this |
|---|---|
| Play again | Double-click **Start AI Arcade.cmd**. No settings pop-up this time |
| Change provider or key | In the AI Arcade window click **Model settings**, then **Test key**, then **Save and start** |
| Update to a new version | Delete the old app folder and extract the new zip. Your data stays |
| Find my data | `%LOCALAPPDATA%\AIArcade` (paste it into the Explorer address bar). It holds the accounts database, `player_settings.json` (your key, readable only by you) and `logs\` |
| Start completely fresh | Close the app and delete `%LOCALAPPDATA%\AIArcade` |
| Run without a window | In a terminal in the app folder: `runtime\python\python.exe app\launcher\player_launcher.py --headless` (Ctrl+C stops it) |

### A7. Building the Player zip yourself (from the repository)

Do this once, on the computer that makes the zip. You need Python **3.12** and Node.js 22, and the developer
setup (parts B1-B4) must already be done.

```powershell
python scripts/stop.py
```
```powershell
py -3.12 scripts/build_player.py --dry-run
```
```powershell
py -3.12 scripts/build_player.py --dist "C:\Users\<you>\AIArcadeBuild"
```

- `--dry-run` prints the 13 steps and checks the sources, and copies nothing.
- The real build took about 25 minutes on this computer. It installs every framework into the bundle, so the
  output is large (see part C).
- `--dist` puts the output outside OneDrive, so OneDrive does not sync thousands of files. Without it, the output
  goes to `dist/` in the repository, which git ignores.
- `--skip-web-build` reuses the existing `web/.output`. Use it while a developer arcade is running, because
  rebuilding would replace the files that arcade is serving.
- The build ends with an **audit**. It fails if a `.env`, a database, a key, `player_settings.json` or a
  key-shaped string got into the bundle.
- On GitHub, pushing a `v*` tag runs `.github/workflows/release-player.yml`. That workflow builds the Windows and
  Linux zips and attaches them to a Release.

Use `py -3.12` and not plain `python` when more than one Python is installed. The build copies the Python that
runs it into the bundle, and the AI frameworks are pinned and tested on 3.12.

---

## Part B: Developer

### B1. Prerequisites

| Tool | Version | Check with |
|---|---|---|
| Python | 3.12 (`py -3.12` on Windows if you have several) | `py -3.12 --version` |
| Node.js | 22 LTS | `node --version` |
| PostgreSQL | 16 or newer (tested with 16; 18 works the same) | `Get-Service postgresql*` shows **Running** |
| Git | any | `git --version` |
| Docker Desktop | only for B6 (the full stack) | `docker --version` |

The developer setup stores accounts, sign-in tokens and results in **PostgreSQL**. If it is not installed yet, get
the Windows installer from https://www.postgresql.org/download/windows/. Keep port **5432**, set a password for
the `postgres` superuser and write it down. pgAdmin is optional. The installer creates a Windows service
(`postgresql-x64-<version>`) that starts with Windows.

### B2. Create the database (once)

`psql` is not on PATH after the installer. Use its full path, and change `18` to your version:

```powershell
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -h localhost
```

Type the `postgres` password. At the `postgres=#` prompt, paste these three lines. Choose your own password,
using letters and digits only so it needs no escaping in a URL:

```sql
CREATE ROLE arcade_dev LOGIN PASSWORD 'choose-a-password';
CREATE DATABASE arcade_dev OWNER arcade_dev;
\q
```

This makes a login `arcade_dev` that owns an empty database `arcade_dev`. You do **not** create tables: the
gateway creates `users`, `refresh_tokens`, `reset_tokens` and `results` itself the first time it starts.

With pgAdmin instead: right-click **Login/Group Roles**, choose **Create**, name it `arcade_dev`, set a password
on *Definition* and tick *Can login* on *Privileges*. Then right-click **Databases**, choose **Create**, name it
`arcade_dev` and pick owner `arcade_dev`.

### B3. Point the arcade at PostgreSQL (once)

In the repository folder (`cd "<path to>\11_ai_arcade"`):

```powershell
copy .env.example .env
```

Open `.env` in your editor and fill in this one line, using the password from B2:

```
DATABASE_URL=postgresql+psycopg://arcade_dev:choose-a-password@localhost:5432/arcade_dev
```

| Part | Meaning |
|---|---|
| `postgresql+psycopg` | PostgreSQL through the `psycopg` 3 driver (already in `gateway/requirements.txt`) |
| `arcade_dev:choose-a-password` | the login and password from B2 |
| `localhost:5432` | where PostgreSQL listens |
| `/arcade_dev` | the database name |

Leave the other lines empty for now. With `LLM_PROVIDER` empty you get the free practice model. `.env` is
git-ignored: never commit it and never paste its contents anywhere.

Optional, only if you also run Redis locally: `REDIS_URL=redis://localhost:6379/0` moves the rate-limit counters
from memory to Redis.

### B4. One-time setup

Run these from the repository folder:

```powershell
cd "<path to>\11_ai_arcade"
```
```powershell
python scripts/setup.py --build-web
```

The setup script:

1. creates five virtualenvs: `.venv` (scripts, tests, evals, report) and `gateway/.venv`, `mystery/.venv`,
   `kitchen/.venv`, `quiz/.venv`. Each AI framework pins different package versions, so they cannot share one;
2. installs each `requirements.txt`, and upgrades pip first. This includes `psycopg[binary]` for PostgreSQL;
3. runs `npm install` in `web/` and, with `--build-web`, builds the Nuxt app into `web/.output`.

Run it again after you change any `requirements.txt` or `web/package.json`.

### B5. Start, check the database, play, stop

**1. Start.**

```powershell
python scripts/start.py
```

- Before starting anything, it checks that PostgreSQL answers on the host and port in `DATABASE_URL`. If not, it
  says *"PostgreSQL is not answering on localhost:5432"*. Start the service (Windows: **Services**, then
  `postgresql-x64-<version>`, then **Start**) and run `start.py` again.
- It starts the gateway (8300), mystery (8301), kitchen (8302), quiz (8303) and the web server (3100), all on
  127.0.0.1 only, and waits until every `/health` answers.
- It ends with **`Database: PostgreSQL, database 'arcade_dev' on localhost:5432`**. If it says `SQLite`
  instead, `DATABASE_URL` is not set in `.env`: go back to B3.

**2. Check that the tables exist.**

```powershell
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U arcade_dev -h localhost -d arcade_dev -c "\dt"
```

You should see `refresh_tokens`, `reset_tokens`, `results` and `users`.

**3. Use the arcade in the browser.**

| Order | Go to | What you do |
|---|---|---|
| 1 | **http://localhost:3100** | You land on `/login` because you are signed out |
| 2 | **Create account** | Enter an email, a username and a password of at least 10 characters |
| 3 | Home page | You see the three game cards |
| 4 | Midnight Mansion, Fridge Wars or Quiz Showdown | Play one game to the end |
| 5 | That game's **Leaderboard** | Your result is there |
| 6 | **http://localhost:3100/api/health** | Optional: JSON showing every game is up and which model is in use |

**4. See your data in PostgreSQL.**

```powershell
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U arcade_dev -h localhost -d arcade_dev -c "SELECT username, game_id FROM users;" -c "SELECT game, outcome, points FROM results;"
```

The `users` table holds only an Argon2id hash of each password, never the password itself.

**5. Stop.**

```powershell
python scripts/stop.py
```

This stops every service. PostgreSQL keeps running, and your accounts stay in it for next time.

| Detail | Developer local run |
|---|---|
| Accounts, sign-in tokens, results, leaderboards | **PostgreSQL** `arcade_dev` (from `DATABASE_URL`) |
| Game state (cases, orders, quiz rounds, LangGraph checkpoints) | One SQLite file per game in `data_runtime/`, the same as in Docker. Each game owns its own state |
| Model | The practice model (`LLM_PROVIDER=fake`) unless `.env` says otherwise. It costs nothing |
| Rate limits | In memory, or Redis if `REDIS_URL` is set |
| Secrets (JWT, internal) | From `.env`, or generated once into `data_runtime/dev_secrets.env` |
| Logs | `data_runtime/logs/<service>.jsonl` |
| Forgot-password mail | Off unless the `SMTP_` settings are in `.env` |

**Start again with empty accounts:** run `python scripts/stop.py`, then run this as `postgres` (it deletes every
account and result in `arcade_dev`):

```sql
DROP DATABASE arcade_dev;
CREATE DATABASE arcade_dev OWNER arcade_dev;
```

**To use a real model:** fill in `LLM_PROVIDER`, `LLM_MODEL` and `LLM_API_KEY` in `.env` yourself. Then run
`stop.py` and `start.py` again.

**The automated tests** do not use your PostgreSQL. Every test creates its own throw-away SQLite database
(working rule 9), so the tests never touch your accounts and need no setup.

### B6. The full stack with Docker (PostgreSQL, Redis, Mailpit, HTTPS)

```powershell
python scripts/stop.py
```
```powershell
docker compose up --build
```

1. The first run builds the images, which takes a few minutes.
2. `secrets-init` generates `JWT_SECRET`, `INTERNAL_SECRET` and the Postgres password into a Docker volume, so
   no `.env` is needed.
3. Open **https://arcade.localhost**. Caddy serves it with a local certificate, so the browser warns until you
   trust it (see SECURITY.md). You can also use **http://localhost:3100**.
4. Password-reset mails land in Mailpit: **http://localhost:8025**.
5. To stop, press `Ctrl+C`, then run `docker compose down`. Add `-v` to also wipe the database and secrets.

If port 80 or 443 is taken, set `ARCADE_HTTP_PORT` / `ARCADE_HTTPS_PORT` before `docker compose up`.

### B7. Tests and checks

Each service runs its tests from its own folder, with its own venv:

```powershell
.venv\Scripts\python -m pytest tests/shared tests/system tests/attacks
```
```powershell
cd gateway; .venv\Scripts\python -m pytest; cd ..
```
```powershell
cd mystery; .venv\Scripts\python -m pytest; cd ..
```
```powershell
cd kitchen; .venv\Scripts\python -m pytest; cd ..
```
```powershell
cd quiz; .venv\Scripts\python -m pytest; cd ..
```

These checks run against a running arcade (start one first with B5 or B6):

```powershell
python scripts/run_attacks.py
```
```powershell
python scripts/run_attacks.py --base-url https://arcade.localhost
```

Use the first for B5 and the second for Docker. Then:

```powershell
python evals/run.py --model fake
```
```powershell
python scripts/scan_secrets.py
```
```powershell
python scripts/selfcheck.py
```

Two commands call the real model and cost money, so run them on purpose:
`python report.py --runs 20 --yes` and `python evals/run.py --model real`.

### B8. Developer tools

| Tool | Command | Opens |
|---|---|---|
| ADK web UI for the quiz agents | `python scripts/adk_web.py` | http://localhost:8000 |
| Hot-reload web pages while editing `web/` | `python scripts/start.py --web dev` | http://localhost:3100 |
| Stay attached to the terminal (Ctrl+C stops) | `python scripts/start.py --foreground` | |
| Traces (optional) | set `TRACE_ENDPOINT` and run Phoenix | http://localhost:6006 |

---

## Part C: What was built and checked (2026-12-04)

Build command (with the developer arcade running, so the web pages were not rebuilt):
`py -3.12 scripts/build_player.py --skip-web-build --dist "%USERPROFILE%\AIArcadeBuild"`

| Output | Size |
|---|---|
| `%USERPROFILE%\AIArcadeBuild\ai-arcade-player-windows-x64\` | about 1.5 GB: Python 3.12.6 runtime 143 MB, Node 26 runtime, code and packages 1.4 GB |
| `%USERPROFILE%\AIArcadeBuild\ai-arcade-player-windows-x64.zip` | 516 MB (audit clean) |

The first build found four problems, which are now fixed in `scripts/build_player.py` and
`scripts/arcade_runner.py` (DECISIONS 104-107):

1. Packages were to be installed with the copied runtime, which has no pip. They are now installed with the
   Python that runs the build.
2. The kitchen (CrewAI) crashed: `pywin32` needs its `.pth` file, which Python ignores in PYTHONPATH folders.
   Bundled services now start through `service_boot.py`, which reads those files.
3. The web server could not start: the copy step dropped `.output/server/node_modules`. It is kept now.
4. The audit rejected public CA certificates and `.env.example` templates that come inside third-party
   packages. These are now allowed inside `_deps` only, and only when they hold no private key.

End-to-end check of the bundle, started exactly as the launcher starts it (bundle layout, player mode, the
bundled Python and Node) on spare ports, because the arcade's own ports were in use:

| Check | Result |
|---|---|
| gateway, mystery, kitchen, quiz `/health` | 200, all four |
| web `/api/health` through the bundled Node | 200 |
| Register, then sign in, through the web app | 201, then 200 |
| `/api/me` | username and Game ID |
| Start a quiz | 201 |
| Leaderboard, login page | 200, 200 |
| Audit (no `.env`, database, key, settings or key-shaped string) | clean |

Not tested: the window itself (the tkinter settings pop-up) from the built folder, double-clicking
`Start AI Arcade.cmd` on the real ports, and the GitHub release workflow. To try the window, close the
developer arcade and Docker, then double-click `Start AI Arcade.cmd` in the build folder.

PostgreSQL developer path: checked against a throw-away PostgreSQL 16. The gateway created `users`,
`refresh_tokens`, `reset_tokens` and `results`, and register, sign-in, recording a result and the leaderboard
all worked.
