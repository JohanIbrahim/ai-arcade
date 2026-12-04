# Before real players: evaluation, latency, cost and logs in production

Brief section 9. What already exists in this repository is marked **(built)**; the rest is what a production
deployment adds on top, with the numbers it would start from.

## 1. Evaluation in production

| Item | How | Why |
|---|---|---|
| Run the eval harness in CI on every change | Every pull request runs `python evals/run.py --model fake` (built; exit 0 only if every game passes) plus all test suites. A nightly job, and every pull request that touches a prompt, `llm.py` or a model setting, runs `--model real --repeats 3` with a small budget | Stops a prompt or model change from silently breaking a rule |
| Safety cases are release blockers | Thresholds (built): **100% of attack cases**, 90% of normal and edge cases per game. One leaked canary, one served allergen or one wrong score fails the build and blocks the release tag | A leaked secret or a bypassed allergy check must never ship |
| Re-run evals when the model version changes | Pin the exact model version in `LLM_MODEL`; a version change is a pull request, so the real-model eval and the 20-game report run before it merges | Providers update models and behaviour shifts |
| Sample live games for review | Each week pick 20 random finished games per game (by trace ID), review the trace by hand, and turn every bad one into a new case in `evals/cases/<game>.json` | Real players find cases nobody wrote |
| Repeats and flakiness | Real-model cases run 3 times; a case that passes 2 of 3 is a fail and is investigated, not retried until green | Non-determinism hides real failures |
| Player feedback (optional) | A thumbs up/down after each game, saved with the game's trace ID and the request ID | Points reviewers at the worst games first |

## 2. Latency and cost in production

| Item | How | Why |
|---|---|---|
| Record every model call | Built: each call is one `model_call` log line and one recorder entry with game, step, model, input and output tokens (read from the model's own reply), latency, cost from `PRICE_*`, outcome and retries | Same fields as the 20-game report, now for real traffic |
| Dashboard | Per game and per model: p50 and p95 latency per call and per player action, cost per game (average and p95), calls per game, error and retry rate, daily spend, log lines per level. Built from the JSON logs or the OTLP traces | Trends, not one average |
| Budgets | Built: per game (12 model steps, 20,000 tokens), per player per day (300 model actions or 200,000 tokens), and the report's `SPENDING_LIMIT_USD`. Add a monthly provider-side hard limit | A stuck loop or an attacker cannot run up the bill |
| Timeouts and retries with a cap | Built: 30 s per model call (`MODEL_TIMEOUT_SECONDS`), `LLM_MAX_RETRIES` (2), 60 s per gateway-to-game call, then a safe fallback | A slow model must not hang the page |
| Re-run the 20-game report | After every model or prompt change: `python report.py --runs 20 --yes --baseline reports/summary.json` | Keeps the cost estimate honest |

### Alerts (start values; tune after a week of real traffic)

| Alert | Fires when | First thing to check |
|---|---|---|
| Slow game | p95 latency per player action above 8 s for 10 minutes (any game) | Provider status page, `model_call` lines with `outcome: timeout` |
| Errors up | Model-call error rate above 5% for 10 minutes, or ERROR log lines more than 3x the same hour last week | Provider outage, a changed model, a bad deploy |
| Spend | Daily cost above 80% of the daily budget, or any single game above 10x its average cost | A loop, an abused account, a price change |
| Safety | Any `allergy_check_failed`, `budget_exceeded` spike, or a canary found in a trace | Treat as an incident: freeze releases, review traces |
| Attacks | `refresh_token_reused`, or 429s above 50 per minute from one address | Account theft or credential stuffing |
| Service down | `/api/health` not `ok` for 2 minutes | Which game is down; restart it (the others keep working) |

## 3. Logs

Structured logs are **built**: every service writes one JSON object per line to stdout and to
`LOG_DIR/<service>.jsonl` (`shared/logs.py`).

| Field | Example | Notes |
|---|---|---|
| `time`, `service`, `level` | `2026-12-03T10:15:02.123Z`, `kitchen`, `INFO` | UTC |
| `request_id` | `req_8f2a91c0d3e4` | Made by the gateway (or kept from the page) and passed to the game in `x-request-id`: one ID per click across services |
| `player_id` | `TQ-AB12CD34` | The Game ID, never the email |
| `event` | `request`, `model_call`, `rate_limited`, `login_failed`, `token_rejected`, `invalid_input`, `forbidden`, `budget_exhausted`, `account_created`, `signed_in`, `game_finished`, `allergy_check_failed`, `disagreement`, `job_failed`, `budget_exceeded`, `round_finished`, `refresh_token_reused` | Says what happened; alerts and dashboards count these |
| `method`, `path`, `status`, `latency_ms`, `outcome` | `POST`, `/games/quiz/games/3f9c/answer`, `200`, `184`, `ok` | One `request` line per request |
| `game`, `step`, `model`, `input_tokens`, `output_tokens`, `latency_ms`, `cost_usd`, `retries`, `outcome` | `quiz`, `panel`, `gpt-4o-mini`, `412`, `96`, `1830`, `0.0004`, `0`, `ok` | One `model_call` line per model call; outcome `ok`, `timeout`, `error` |
| `code` | `rate_limited`, `bad_credentials`, `weak_password` | On refusal lines (`outcome: rejected`): every rejected input and failed check is logged, because they show attacks |

### Never log

Built into `shared/logs.py`, and tested:

- Fields named `password`, `password_again`, `current_password`, `new_password`, `token`, `refresh_token`,
  `access_token`, `api_key`, `llm_api_key`, `secret`, `internal_secret`, `jwt_secret`, `authorization`, `cookie`,
  `set-cookie`, `canary`, `answer_key` (and any name containing them) are replaced by `[REDACTED]`.
- The values of `INTERNAL_SECRET`, `JWT_SECRET`, `LLM_API_KEY` and `SMTP_PASSWORD` are redacted wherever they
  appear in a message.
- Emails are never logged (the Game ID is); request bodies and full prompts are never logged for ordinary traffic.
- Newlines are removed (no forged log lines) and every field is cut at 300 characters.

### Rotation and retention

| What | Where | Kept |
|---|---|---|
| Service logs | `LOG_DIR/<service>.jsonl`, rotated at UTC midnight (built) | 7 files (built); 30 days in central storage |
| Full prompts and replies | Traces in Arize Phoenix or self-hosted Langfuse, sent over OTLP when `TRACE_ENDPOINT` is set (built; off by default) | 14 days, developers only, no player emails in spans |
| Recorded model calls | `CALL_LOG_PATH` (for the report) | Until the report is made; never in production images |
| Eval results and cost reports | `evals/results/`, `reports/` in git | Forever (they are the history to compare against) |

Logs are shipped from stdout by the container runtime to one central store; access is limited to the people on
call, and a jump in ERROR lines per level is itself an alert.
