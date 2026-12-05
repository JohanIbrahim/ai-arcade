# Real-model proof, honest usage, one optimization (2026-12-05)

## harness/spend_ledger.py
Keeps one running total of real model spending per task name in `data_runtime/spend/<task>.json`.
It exists because the old spending limit was checked per report run only, so several runs and the evals could
each spend the whole limit. report.py, evals/run.py and scripts/proof_calls.py check it before each game or case
and add the provider-priced cost after it. Code owns the stop: a run never starts work that could cross the limit.

## shared/recorder.py, mystery/llm.py, kitchen/crew.py, quiz/llm.py (usage)
Token counts now come only from what the provider returned. If a provider returns no usage, the call is stored as
unknown (None), shown as a blank cell in the CSV and null in the logs, never as an estimate or 0.
Cached input and reasoning tokens are kept as a breakdown (`calls_extra.csv`); Gemini's thinking tokens are added
to output because Google bills them as output, while LiteLLM's counts already include them.

## report.py (run records)
Every benchmark run is saved, never overwritten, in `reports/runs/<run id>/` with a meta.json: UTC times, git
revision, framework versions, a settings fingerprint without secrets and what each service said it runs.
`--select` rebuilds the final hand-in files from a chosen run, so the report always matches a real run.

## scripts/proof_calls.py
Saves the model calls of a game played by hand in the browser (step, time, tokens, outcome; no prompts, keys or
emails) to `docs/proof/<run id>/` and adds their cost to the ledger. It is the evidence behind
`docs/MODEL_AGNOSTIC_PROOF.md`.

## gateway/main.py, gateway/proxy.py, web/app/layouts/default.vue (model label)
The header label (Practice model / Real model: provider) now comes from each game service's own /health, read by
the gateway, instead of the gateway's own settings. So the label shows what the games really run.

## quiz/llm.py (Decision 124)
The quiz agents ask the model for no hidden reasoning (`reasoning_effort="none"`). The quiz makes 30 calls a game
and about half of its output tokens were hidden reasoning, billed at the output price. Code still decides the
right answer, points and timers, so this can change cost and speed but not who wins.
