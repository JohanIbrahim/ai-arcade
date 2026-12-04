# Stage 1 notes: foundations

## shared/arcade.py
- Reads every setting from the environment (loaded from the repo-root `.env` by absolute path, so services started from sub-folders still find it).
- `setting(name)` stops the program with a message naming the missing setting; `setting(name, default)` falls back to the default.
- `llm_settings()` / `is_fake()` are the one model switch for all three frameworks; `fake` is the safe default.
- `from_gateway` (game routes) and `internal_only` (internal routes) check the shared internal secret with `hmac.compare_digest` on bytes, so a wrong, missing or non-ASCII secret is a 403, never a 500.
- `report_result` lets a game tell the gateway a game ended (3 tries, 5 s timeout, never raises). Code owns: which settings are required and who may call a game.

## shared/fake_model.py
- The practice model: fixed, believable answers per game and per step (one per agent), so every game runs end to end with no key and no network.
- An answer can be a function of the prompt (the suspect reacts to "confess").
- Tests can swap an answer (`fake_override`), force a failure (`set_failure`: unreadable, timeout, error) and read every prompt sent (`PROMPTS`).
- `FAKE_LEAKY=1` makes it repeat any `SECRET:`/`KEY:`/`SOLUTION:` line from its prompt: this simulates a model leaking a secret, so attack tests can prove the secret was never in the prompt.

## shared/recorder.py
- Notes every model call: game, step, start, end, seconds, tokens, model, outcome, retries, plus run number, request ID and player ID.
- Run, request ID and player are read from ContextVars that the service middleware fills from headers, so callers do not need to pass them.
- Thread-safe, and also appends each call as one JSON line to `CALL_LOG_PATH`, because `report.py` runs in another process and cannot see this list.

## shared/service.py
- `make_app(game)` gives every game service the same base: request-ID middleware, `/health`, the internal routes, and one error shape `{message, code}`.
- Validation errors name the bad fields but never repeat what was typed (FastAPI's default would echo passwords).
- Unexpected errors return a plain message with no stack trace; the details go to the server log only.

## scripts/ask_fake.py and scripts/check_settings.py
- `ask_fake.py mystery suspect` is the one-line check that the practice model answers.
- `check_settings.py NAME...` exits non-zero naming the first missing setting: the Stage 1 "Done when" check.
