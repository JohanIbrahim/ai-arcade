# Running the AI Arcade with a real model on Windows

This guide follows `docs/RUN_GUIDE_WINDOWS.md` (install, PostgreSQL, Redis, first start). Do that first. Here you
switch from the practice model to a real one, check that every service really uses it, play, measure cost and
run the evals, all under one spending limit. Commands are for **CMD**; the project folder is shown as
`C:\Projects\11_ai_arcade` (use your own path).

**Never** paste an API key into a chat, a command line, a screenshot or a commit. Keys go only in `.env`
(developer) or the Player's settings window, both of which stay on your computer.

---

## 1. Where the model settings come from

Four settings choose the model, the same for every framework:

| Setting | Meaning | Example |
|---|---|---|
| `LLM_PROVIDER` | who serves the model | `openai`, `google`, `anthropic`, `ollama`, `openrouter`, `custom`, `fake` |
| `LLM_MODEL` | the bare model name, no prefix | `gpt-6-luna`, `gemini-3.5-flash-lite` |
| `LLM_API_KEY` | your key for that provider | (never shown anywhere) |
| `LLM_BASE_URL` | only for `custom`/`ollama`/a proxy; leave empty otherwise | |

Which value wins (first match):

1. **`python scripts\start.py --practice`**: always the practice model, whatever else says.
2. **`python scripts\start.py`** (developer mode): every non-empty line of `.env` is handed to the gateway, the
   three games and the web app; a value in `.env` beats one set in the CMD window.
3. **A service, `report.py` or `evals\run.py` started by hand**: a value set in the CMD window (`set NAME=...`)
   wins; `.env` only fills names that are not set (`shared/arcade.py`, `load_dotenv` without override).
4. **The Player** (`ARCADE_MODE=player`): `.env` is never read; the Player's settings window
   (`player_settings.json` in `%LOCALAPPDATA%\AIArcade`) is the only source.
5. **Docker Compose**: reads `${LLM_PROVIDER}` and friends from `.env` when it starts the containers.
6. Nothing set: `LLM_PROVIDER=fake`, the free practice model.

Each adapter adds the provider prefix itself: LangChain (`mystery/llm.py`, `init_chat_model(model,
model_provider)`), CrewAI (`kitchen/llm.py`, `LLM(model="provider/model")`), ADK (`quiz/llm.py`, `LiteLlm` or ADK's
own Gemini client for `google`). No model name is written in the code.

## 2. OpenAI (the provider used for the proof)

1. Open `.env` in Notepad:

   ```cmd
   cd /d "C:\Projects\11_ai_arcade"
   notepad .env
   ```

2. Make these lines read (type your key after the `=`, no quotes, no spaces):

   ```
   LLM_PROVIDER=openai
   LLM_MODEL=gpt-6-luna
   LLM_API_KEY=
   PRICE_INPUT_PER_M=0.10
   PRICE_OUTPUT_PER_M=0.50
   SPENDING_LIMIT_USD=5
   ```

   Prices are OpenAI's published standard rates for gpt-6-luna, checked 2026-12-05. Check them again on the
   OpenAI pricing page before a new run and change both lines if they moved.
3. Save, close Notepad. Check the names without showing values:

   ```cmd
   .venv\Scripts\python.exe scripts\check_settings.py
   ```

## 3. Gemini (second provider)

Use a **Gemini Developer API key** from Google AI Studio (https://aistudio.google.com, "Get API key"). A Vertex AI
project or service-account file is a different product and does not go in `LLM_API_KEY`.

In `.env`:

```
LLM_PROVIDER=google
LLM_MODEL=gemini-3.5-flash-lite
LLM_API_KEY=
PRICE_INPUT_PER_M=0.30
PRICE_OUTPUT_PER_M=2.50
```

`gemini-3.5-flash-lite` and its prices are from Google's Gemini API models and pricing pages (checked 2026-12-05);
the arcade has not yet called it on this computer, so check both pages first. Keep the OpenAI lines in a note if you
want to switch back. Gemini's thinking tokens are billed as output; the quiz adds them to the output count
(`quiz/llm.py`, `usage_tokens`).

## 4. Start and check what really runs

```cmd
cd /d "C:\Projects\11_ai_arcade"
python scripts\stop.py
python scripts\start.py
curl http://127.0.0.1:8300/api/health
```

- **Expected:** `"games": {"mystery": {"available": true, "provider": "openai", "model": "gpt-6-luna",
  "practice": false}, ...}` for all three games, and `"games_provider": "openai"`. No key appears.
- The site header at http://localhost:3100 shows **Real model: openai** (or **Practice model**). The label comes
  from each game's own `/health`, so it is what the games really run.
- A model error shows a message in the game (for example "The house falls silent. Try again." in the
  Mansion, "The order failed" in Fridge Wars). The arcade never quietly falls back to the practice model.

## 5. Play

Open http://localhost:3100, create an account (any `@example.com` address works), and play. Each model call is
recorded with its provider-returned tokens. To keep sanitized evidence of a game you just played (no prompts, keys
or emails) and add its cost to the spending ledger:

```cmd
.venv\Scripts\python.exe scripts\proof_calls.py clear
rem ... play one game in the browser ...
.venv\Scripts\python.exe scripts\proof_calls.py save 20261205-ui-openai-gpt-6-luna mystery
```

Keep the Browser window in view while playing: a hidden or minimised tab pauses the 3D scene, so new surface text
waits until you look again.

## 6. One spending limit for everything

`SPENDING_LIMIT_USD` is a ceiling for a whole **task** (a name you choose, for example `130e`):
`report.py --task 130e`, `evals\run.py --model real --task 130e` and `proof_calls.py save` add their real cost to
`data_runtime\spend\130e.json` and refuse to start a game or eval case that could cross the limit. Nothing resets it
except deleting that file yourself. See what is spent:

```cmd
.venv\Scripts\python.exe -c "import sys; sys.path.insert(0,'harness'); import spend_ledger; print(spend_ledger.spent('130e'))"
```

## 7. Cost and latency benchmark

```cmd
.venv\Scripts\python.exe report.py --runs 20 --warmup 1 --task 130e --label baseline --run-only
```

- It first prints the expected calls and a price-based estimate, then asks `Continue? (y/n)`.
- Every run is kept in `reports\runs\<run id>\` (CSV, `summary.json`, Markdown, `calls_extra.csv` with cached and
  reasoning tokens, `meta.json` with UTC times, git revision, framework versions and a settings fingerprint without
  secrets). Runs are never overwritten.
- Pick the run for the hand-in and compare with an earlier one (no model calls):

  ```cmd
  .venv\Scripts\python.exe report.py --select <after run id> --baseline-run <baseline run id> --change-note docs\NOTES\one-change.md
  ```

## 8. Evals with the real model

```cmd
.venv\Scripts\python.exe evals\run.py --model real --task 130e
.venv\Scripts\python.exe evals\run.py --model fake
```

Real runs use 3 repeats and pass only when every repeat passes (attacks 100%, normal and edge cases 90%). Cases
that need fault injection run only with the practice model and are listed as skipped.

## 9. Back to the free practice model

Set `LLM_PROVIDER=fake` in `.env` (or start with `python scripts\start.py --practice`), then restart.
