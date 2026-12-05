# AI Arcade

Three small AI games behind one account: **Midnight Mansion** (a murder mystery), **Fridge Wars** (an AI kitchen)
and **Quiz Showdown** (a quiz against three AI contestants). The AI writes the words; plain code decides who wins,
what is safe to eat, and every score.

- [For players](#for-players): download, install, first-run setup, play
- [Game rules and leaderboards](#game-rules-and-leaderboards)
- [What a game costs](#what-a-game-costs)
- [For developers](#for-developers): quickstart (details in [DEVELOPING.md](DEVELOPING.md))
- [Troubleshooting](#troubleshooting)

---

## For players

Step-by-step Windows (CMD) instructions for every way to run the arcade, including the practice model
that needs no key, are in [docs/RUN_GUIDE_WINDOWS.md](docs/RUN_GUIDE_WINDOWS.md).

You need nothing else installed: no Python, Node or Docker. For real AI answers you need an API key from an AI
provider, or a model running on your own computer with Ollama. Without either, choose the free **practice
model** in the first-run window: every game works, but the answers are canned.

### 1. Download

Open the repository's **Releases** page on GitHub and download the file for your computer:

| Your computer | File |
|---|---|
| Windows 10 or 11 (64-bit) | **`AI-Arcade-Setup-<version>.exe`**: one installer, nothing else needed |
| Linux (64-bit, with a desktop) | `ai-arcade-player-linux-x64.tar.gz` |

(Windows also gets `ai-arcade-player-windows-x64.zip`, the same app without an installer, for people who cannot
run installers.)

### 2. Install

**Windows:** double-click `AI-Arcade-Setup-<version>.exe`.

1. If Windows shows *"Windows protected your PC"*, click **More info**, then **Run anyway**. The app is not
   code-signed. There is no administrator prompt: AI Arcade installs only for you, in
   `%LOCALAPPDATA%\Programs\AI Arcade`.
2. Click **Next**. Tick **Put an AI Arcade shortcut on the desktop** if you want one, then click **Install**.
   Copying the files takes a minute or two.
3. Leave **Start AI Arcade now** ticked and click **Finish**.

Next time, open **AI Arcade** from the Start menu or the desktop. To remove it, go to **Settings > Apps >
Installed apps > AI Arcade > Uninstall**.

**Linux:** `tar -xzf ai-arcade-player-linux-x64.tar.gz -C ~/.local/opt` (or any folder you like). Then
double-click `start-ai-arcade.sh`, or copy `ai-arcade.desktop` to `~/.local/share/applications/` to get it in
your applications menu.

Your accounts, scores and settings are kept in your own data folder, not in the app folder:
`%LOCALAPPDATA%\AIArcade` on Windows and `~/.local/share/ai-arcade` on Linux. Installing a newer version (just
run the new Setup.exe) or uninstalling keeps them.

### 3. First-run setup

The first time, a small window asks which AI model to use:

| Field | What to put |
|---|---|
| Model provider | OpenAI, Anthropic, Google Gemini, OpenRouter, Ollama (on this computer), another OpenAI-compatible server, or the practice model |
| Model name | The model's own name without a prefix, for example `gpt-6-luna`, `gemini-3.5-flash-lite`, `llama3.2` |
| API key | Your key from that provider (hidden while you type). Not needed for Ollama or the practice model |
| Base URL (optional) | Only for OpenRouter, Ollama or your own server, for example `http://127.0.0.1:11434` |
| Forgot-password email (optional) | An email address and an **app password** (not your normal password) so "Forgot password" can send you a link. Leave it empty and the sign-in page says "Password reset is off" |

Press **Test key**: it sends one tiny request to the provider you chose and says **Connection verified!** or
exactly what went wrong. Then **Save and start**.

Your key is saved only on this computer, in `player_settings.json` in your data folder (readable only by you).
It is never put in the app, the repository or a game's answers.

**Switching provider** needs no code: open the AI Arcade window, click **Model settings**, pick another provider
and model, press **Test key**, then **Save and start**. The games restart with the new model.

**The practice model** is free and offline. Its answers are canned, so it is good for trying the games but not
for real play.

### 4. Play

Your browser opens at **http://localhost:3100**. Create an account (email, username, a password of at least 10
characters) and pick a game. Everything runs on your own computer; nothing crosses the network except the calls
to your AI provider. **Closing the AI Arcade window stops the games.**

The sign-in limits (5 wrong passwords per 15 minutes, and so on) count in memory in the Player build, because it
is one program on one computer; they reset when you close the app.

---

## Playing in 3D

Every game is played inside a large embedded 3D stage (about 82% of the window height). There is no side panel and
no app fullscreen mode (use the browser's own if you like). Text lives in the world: the Mansion notebook and
evidence board, the kitchen chalkboard, recipe card and star board, the quiz studio screen and podium screens.
When you inspect a surface, real input fields appear over it; long text has a pager beside it.

| Control | What it does |
|---|---|
| **W A S D** (Mansion, kitchen) | Walk your character (the detective, the head chef) relative to the camera; the camera follows |
| **E** (Mansion, kitchen) | Use the highlighted person or thing nearby, once per press (the bottom-right hint names it) |
| Click or tap a person or object | The same as walking up and pressing E. Only a button on a surface, the preparation counter or an answer pad sends a command |
| **1-4** or **A-D** (quiz) | Answer the open question (unchanged; the quiz has no walking) |
| Drag / scroll or pinch | Look around / zoom. **Reset camera** returns to the start view |
| **Tab** then **Enter** | Reach and use every pickable thing without a mouse |
| **Help** | The short "How to play" text on the main surface (shown once on your first visit) |
| Sound icon / **Settings** | Mute, volume, Quality (Low, Medium, High) and Motion (follow the system, reduced or full) |

Walking pauses while you type in a field, in dialogs and in the fridge close-up, and stops when the window loses focus.
If the graphics fail (old browser, no WebGL 2, the GPU was reset), the stage shows the reason and **Retry 3D**; the
game, any running timer and your typed text are kept. There is no 2D version. Sounds and surface textures are made
in the browser at runtime (no audio or image downloads). Known limits: phones and screen readers have not been
tested on real devices; the characters are stylised low-poly figures, not scanned or rigged human models.

## Game rules and leaderboards

Every game has its own leaderboard. Only the server writes to it (a game pushes the finished result to the
gateway with a secret the browser never has), and it shows usernames and Game IDs (`TQ-…`), never emails.

### Midnight Mansion (LangChain + LangGraph)

Find the killer and the weapon. Question the five suspects, search the rooms for clues, read the case files and
catch suspects out by presenting a clue that disproves something they said.

| Rule | Value |
|---|---|
| Questions per case | 12 (searching and reading files are free) |
| Longest question | 200 characters |
| Present evidence | Show a found clue against a recorded statement: if it disproves it, the suspect admits it (no strike); close but unproven = no strike; unrelated = one strike; showing the same pair again changes nothing |
| Strikes | 3. A wrong (confirmed) accusation also costs one strike; the third strike and the killer escapes |
| Accusing | Pick a suspect and a weapon, then confirm "Are you sure?" |
| Result | Right suspect **and** right weapon = solved (100 points); three strikes = lost (0) |
| Effort column | Questions used in the solved cases |
| **Ranking** | Most cases solved, then fewest questions used across solved cases, then username A-Z |

The suspects never know the answer: only code (`case.judge`) reads the solution file, and code (`case.ruling`)
decides every strike.

### Fridge Wars (CrewAI)

Each round has a theme (for example *Comfort food*). When you press ready, a 60-second timer starts on the
server: pick up to 12 ingredients from the fridge into the basket, set your allergies and how many people eat.
When time is up the basket is sent for you (an empty basket ends the round with no cooking). A chef writes a
recipe, a nutritionist checks it and a critic scores it on a ten-star board, mentioning the theme.

| Rule | Value |
|---|---|
| Selection timer | 60 seconds from "ready", kept by the server; the last 10 seconds are shown as urgent; you can send the basket early |
| Pass score | 7 out of 10 |
| Redos | Up to 2 (3 attempts). If none passes, the best dish is served if it scored at least 5, otherwise the order is refused |
| Allergies | Checked by code against a list of names for each allergen; a dish holding one is never served |
| Result | Served (points = the critic's score) or refused (0) |
| Effort column | Redos used across served dishes |
| **Ranking** | Highest total critic score for served dishes, then fewest redos across served dishes, then username A-Z |

### Quiz Showdown (Google ADK)

Pick a topic and play 5 rounds against three AI contestants (the Rookie, impulsive; the Professor, careful; the
Joker, a risk-taker). A question writer makes each question and a panel answers. Round 5 is the **Final Wager**.

| Rule | Value |
|---|---|
| Rounds | 5 |
| Time to answer | 30 seconds (plus 2 seconds of grace for the network); late answers score nothing |
| Points | 10 for each right answer in rounds 1-4; one answer per round |
| Final Wager (round 5) | 15 seconds to bet a whole number from 0 to your points before the question is shown; right = plus the bet, wrong or no answer = minus it. The AI bets come from the scores and each one's risk level only. Bets stay hidden until all are in. Best possible total: 80 |
| Answer key | Kept on the server until the round is over |
| Effort column | Rounds played |
| **Ranking** | Most total points across finished games, then most games finished, then username A-Z |

---

## What a game costs

From `reports/summary.json` (20 counted games per game with a real model after one warm-up, run
`20261205T090845Z-merged` on the final code, made by `python report.py --runs 20 --task <task> --label <label> --run-only`
and selected with `--select`):

| Number | Midnight Mansion | Fridge Wars | Quiz Showdown |
|---|---|---|---|
| Model | gpt-6-luna (openai) | gpt-6-luna | gpt-6-luna |
| Average cost per game (USD) | $0.0004 | $0.0005 | $0.0011 |
| Most expensive game (USD) | $0.0004 | $0.0006 | $0.0012 |
| Model calls per game | 5 | 3 | 30 |
| Latency per whole game, average (s) | 7.6 | 11.8 | 16.5 |
| Error rate | 0% | 0% | 0% |

Estimated cost per 100 games: **$0.0670**. Per 1,000 games: **$0.6701** (prices: $0.10 input and $0.50 output per
million tokens, OpenAI's published gpt-6-luna rates checked 2026-12-05; run on 2026-12-05). Token counts are the
provider's own usage. The full report, with the before/after table for the one change (the quiz agents ask for no
hidden reasoning: quiz cost per game -34% in the clean before/after runs, Decision 124), is
`reports/cost_report_2026-12-05.md`; every run is kept in `reports/runs/`.

### Why these frameworks

**How each framework is used here** (technical summary, checked against the code):

- **Midnight Mansion: LangChain + LangGraph.** The investigation is a `StateGraph` in `mystery/graph.py`
  (`build_graph`). `route` sends each turn to one node: `interrogate`, `search_room`, `consult_files` or `confirm`.
  The game state (questions used, notebook, clues) is saved after every turn by a `SqliteSaver` checkpointer
  (`mystery/games.py`), so a game survives a restart. `confirm` pauses the graph with `interrupt(...)` until the
  player answers "Are you sure?", and only then does `after_confirm` route to `judge`. `consult_files` retrieves
  passages from the case files with a small keyword index (`mystery/case_search.py`, `search`). The model only
  writes the suspects' replies and narration (LangChain `init_chat_model`, `mystery/llm.py`).
  - *Tradeoff:* the graph and checkpointer add setup, but a pause before the accusation and resumable state come
    built in instead of hand-written.
- **Fridge Wars: CrewAI.** The kitchen has roles that hand work to each other: an inspector, a chef with a
  nutritionist, and a critic (`kitchen/crew.py`, sequential `Crew`s). A CrewAI `Flow` (`kitchen/flow.py`,
  `CookingFlow`) bounds them: `inspect_pantry` → `cook` → `check_and_judge` (a `@router`) → `serve_dish`,
  `refuse_dish` or a redo, at most two redos. Each task returns a typed result that the next step reads.
  - *Tradeoff:* role prompts and typed handoffs are easy to read, but each role is a separate model call, so a
    redo costs a whole crew run.
- **Quiz Showdown: Google ADK.** Each quiz role is its own `LlmAgent` with an output schema
  (`quiz/quiz_agents/agent.py`). The question writer runs first (`quiz/engine.py`, `write_question`). The panel
  (fact checker, host and three contestants) is one ADK `Workflow` that starts all five agents from `START` at
  the same time and joins them (`panel`, `JoinNode`). Every panel agent gets a fresh session holding only the
  public question (`include_contents="none"`), so none of them sees the answer key.
  - *Tradeoff:* isolation and parallel panel calls are built in, but ADK reaches non-Google models through
    LiteLLM, which is one more layer to configure.
- **What code decides, not the models:** guilt and the question budget (`case.judge`, `MAX_QUESTIONS`); allergies,
  the pass score and redos (`kitchen/rules.py`); points, the timer and rounds (`quiz/engine.py`); every daily and
  per-game budget; sign-in and rate limits (gateway). Secrets never reach a prompt: only `case.judge` reads the
  solution, and the quiz key is removed before the panel runs. Details and proofs are in `HARNESS.md`.

I chose LangGraph for the mystery because an interrogation is a loop of turns with one dangerous step, the accusation, that must pause for
confirmation, and a graph with a checkpointer makes that pause and the saved state explicit. I chose CrewAI for the
kitchen because the job is naturally split between people with different roles who pass a dish along, and a Flow
let me cap the redos in code. I chose Google ADK for the quiz because several agents must answer the same question
at the same time without seeing each other or the answer key, and ADK's workflow and session isolation do exactly
that. If I did it again, I would keep LangGraph for the mystery and ADK for the quiz, but build the kitchen as a
small LangGraph graph (or plain Python calling the model per role) instead of CrewAI, because code already decides
everything that matters there (allergies, the pass score, the redo limit), so the crew framework added weight
without deciding anything.

- **A problem that made a framework feel right.** In the mystery, the accusation must never happen on one click.
  LangGraph's `interrupt()` in the `confirm` node (before `judge`) plus the SQLite checkpointer gave me the "Are you sure?" pause and a case
  that survives a restart without writing my own state machine. When I later added three strikes and Present
  Evidence, they were just new nodes and state fields, and the solution still stayed inside `case.judge`.
- **The hardest framework to set up and debug: CrewAI.** It pins different versions of shared packages (httpx,
  pydantic) than the other frameworks, so it needs its own environment (Decision 95). On Windows it pulls in
  pywin32, which crashed the packaged kitchen until its `.pth` file was loaded (Decision 105). With a real
  reasoning model it sent a temperature the model rejects, and its native OpenAI client has no switch to drop it
  (Decision 123). What I learned: keep each framework in its own venv, test with the real provider early, and
  keep outcomes in plain Python so a framework problem can break a reply but never the rules.
- **Would I keep all three pairings?** Two of them. LangGraph fits the turn loop with a pause, and ADK's parallel
  agents with isolated sessions are exactly what a fair quiz panel needs. I would change the kitchen: its steps
  run one after another with a fixed order and a code-checked redo, which a short graph expresses just as clearly,
  with one less framework to install, pin and debug.

---

## For developers

Prerequisites: Python 3.12 (3.11 works for the gateway; the AI frameworks are tested on 3.12), Node.js 22 LTS,
PostgreSQL 16 or newer, Docker (for the full stack), Git. The full step-by-step guide, from creating the database
to the pages to open, is [RUNNING.md](RUNNING.md). For Command Prompt on Windows, including a manual start with one
window per service, see [docs/RUN_GUIDE_WINDOWS.md](docs/RUN_GUIDE_WINDOWS.md).

```powershell
git clone <your fork> ai_arcade
```
```powershell
cd ai_arcade
```
```powershell
python scripts/setup.py --build-web
```

Create the database once (as the `postgres` user in `psql`), then put its address in `.env`:

```sql
CREATE ROLE arcade_dev LOGIN PASSWORD 'choose-a-password';
CREATE DATABASE arcade_dev OWNER arcade_dev;
```
```powershell
copy .env.example .env
```

In `.env`: `DATABASE_URL=postgresql+psycopg://arcade_dev:choose-a-password@localhost:5432/arcade_dev`. Then start it:

```powershell
python scripts/start.py
```

`start.py` checks that PostgreSQL answers and ends with `Database: PostgreSQL, database 'arcade_dev' on
localhost:5432`; the gateway creates its tables itself. Open http://localhost:3100. `python scripts/stop.py` stops
everything. With `LLM_PROVIDER` empty the practice model is used, so nothing costs money. To use a real model,
fill in the `LLM_` settings in `.env` yourself (never commit it).

The whole system with PostgreSQL, Redis, Mailpit and HTTPS:

```powershell
docker compose up --build
```

Then https://arcade.localhost (Caddy, local certificate) or http://localhost:3100. No `.env` is needed: secrets are
generated into a Docker volume on first start.

Tests, evals and the report (each service's tests run from its own folder and venv):

```powershell
.venv\Scripts\python -m pytest
```
```powershell
cd gateway; .venv\Scripts\python -m pytest; cd ..
```
```powershell
python evals/run.py --model fake
```
```powershell
python report.py --runs 20 --yes
```

`report.py` and `evals/run.py --model real` call the real model and cost money: run them only on purpose.
Everything else (folder map, ports, adding a game, pull-request rules) is in [DEVELOPING.md](DEVELOPING.md); how
a click travels through the system is in [ARCHITECTURE.md](ARCHITECTURE.md).

---

## Troubleshooting

| What you see | What to do |
|---|---|
| "Another program is using the arcade's ports" | AI Arcade is already open (check the taskbar), or another program uses port 3100 or 8300-8303. Close it and start again |
| The browser did not open | Open http://localhost:3100 yourself |
| Test key: "HTTP 401 … Check the API key" | The key is wrong or was revoked. Copy it again from your provider's website |
| Test key: "HTTP 404 … Check the model name" | Use the model's bare name exactly as the provider lists it (no `openai/` prefix, except on OpenRouter) |
| Test key: "HTTP 429" | Your provider account has no credit left or is rate limited |
| Test key: "Cannot reach the server" | No internet, or for Ollama: start Ollama first (`ollama serve`) and pull the model (`ollama pull llama3.2`) |
| "Too many tries. Try again in N seconds" | A limit was reached (for example 5 wrong passwords in 15 minutes); wait the time shown |
| "You have used today's model budget. Come back tomorrow." | Each player has a daily cap of 300 model actions and 200,000 tokens, so nobody can run up the bill |
| "This game is not running right now" | One game stopped. Close the AI Arcade window and open it again; the logs are in the `logs` folder of your data folder |
| "This game has used its model budget" | Each game has a cap on model calls and tokens; finish it or start a new one |
| "Password reset is off" | Open **Model settings** and add an email address and app password |
| Answers look canned and repeat | You are on the practice model; choose a real provider in **Model settings** |
| Linux: nothing happens on double-click | Run `./start-ai-arcade.sh` in a terminal to see the message; `--headless` runs without a window |
| Developer: `docker compose up` says a port is already allocated | Another program uses 80, 443, 3100 or 8300-8303; stop it, or set `ARCADE_HTTP_PORT` / `ARCADE_HTTPS_PORT` |
| Developer: the browser warns about the certificate on https://arcade.localhost | Trust Caddy's local root certificate (see SECURITY.md) or use http://localhost:3100 |
