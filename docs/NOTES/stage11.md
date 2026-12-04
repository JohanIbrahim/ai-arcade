# Stage 11: logs and traces

## shared/logs.py
- Writes one JSON object per line (time, service, level, event, request_id, plus fields) to stdout and, when LOG_DIR is set, to LOG_DIR/<service>.jsonl rotated daily with 7 days kept.
- `clean_fields` hides any field named like a password, token, key, secret, cookie, canary or answer key, hides the configured secret values themselves, removes newlines and cuts long values, so a whole prompt never lands in a log.
- `timed_model_call` times one model call, records it for report.py and writes the `model_call` line (model, tokens, latency, cost, outcome); a recorder listener does the same for calls the games record themselves.

## shared/tracing.py
- Optional OpenTelemetry export to TRACE_ENDPOINT (for example Arize Phoenix); without it every function is a no-op.
- `span` wraps a request or action; `model_span` stores one model call with its full prompt and reply, game, step, provider, model and request_id. Prompts live here, for developers only, never in the logs.

## shared/service.py, gateway/main.py, gateway/security.py
- The request middleware reads or creates the request id, writes one line per request, and names every refusal (failed sign-in, bad token, rate limit, budget, invalid input).
- The gateway passes the same x-request-id to the game, so one click can be followed through both log files.

## Game services
- mystery, kitchen and quiz log finished games, rounds and jobs, budget stops and failed allergy checks, and send their model calls to the trace tool.

## tests/shared/test_logs_and_tracing.py
- Proves redaction, cutting, one-line JSON, rotation, the model_call numbers, tracing on and off, and, with real gateway and mystery processes, that one request id appears in both logs while the password, email, key and internal secret appear nowhere.
