# Cost and latency report, 2026-12-05

Provider `openai`, model `gpt-6-luna`. Prices per million tokens: input $0.1, output $0.5. 1 counted runs per game after 0 warm-up run(s) (not counted). Percentiles use the nearest-rank method.

Run `20261205T041923Z-final-smoke` (all files and the meta.json sidecar: `reports/runs/20261205T041923Z-final-smoke/`).

## mystery

| Measure | Value |
|---|---|
| Runs counted | 1 |
| Model calls per game | average 5.00, maximum 5 |
| Latency per call (s) | average 1.640, p50 1.210, p95 3.076 |
| Latency per player action (s) | p50 1.101, p95 3.097 |
| Latency per whole game (s) | average 8.245, p95 8.245 |
| Tokens per game | input 875, output 402 (average) |
| Cost per game | average $0.0003, most expensive run $0.0003 |
| Error and retry rate | errors 0.0% of calls, retries 0.0% of calls |

## kitchen

| Measure | Value |
|---|---|
| Runs counted | 1 |
| Model calls per game | average 3.00, maximum 3 |
| Latency per call (s) | average 3.790, p50 3.225, p95 5.736 |
| Latency per player action (s) | p50 16.193, p95 16.193 |
| Latency per whole game (s) | average 12.903, p95 12.903 |
| Tokens per game | input 2087, output 622 (average) |
| Cost per game | average $0.0005, most expensive run $0.0005 |
| Error and retry rate | errors 0.0% of calls, retries 0.0% of calls |

## quiz

| Measure | Value |
|---|---|
| Runs counted | 1 |
| Model calls per game | average 30.00, maximum 30 |
| Latency per call (s) | average 1.518, p50 1.155, p95 2.477 |
| Latency per player action (s) | p50 1.320, p95 9.130 |
| Latency per whole game (s) | average 23.379, p95 23.379 |
| Tokens per game | input 4936, output 1019 (average) |
| Cost per game | average $0.0010, most expensive run $0.0010 |
| Error and retry rate | errors 0.0% of calls, retries 0.0% of calls |

## Whole arcade

| Measure | Value |
|---|---|
| Model calls per game (all games) | average 12.67 |
| Cost per game (all games) | average $0.0006 |
| Estimated cost per 100 games | $0.0604 |
| Estimated cost per 1,000 games | $0.6038 |
| Error rate | 0.0% of calls |

## What this means

If players finish 1,000 games, spread evenly over the three games, the model bill would be about $0.6038 (about $0.0604 per 100 games). Mystery costs $0.0003, Fridge Wars $0.0005 and Quiz Showdown $0.0010 per game on average.

The step that costs the most is `cook` in kitchen: 18% of all money spent in this report.

## One change to cut cost or latency

[STUDENT TO FILL] Pick one change (a cheaper model for a simple step such as the quiz host or the mystery narrator, a shorter prompt, parallel calls, or caching), make it, run `python report.py --runs 20 --yes --baseline reports/summary.json` again (copy the old summary first) and the table of before and after appears here.

## Files

- `cost_report_2026-12-05.csv`: one row per model call, warm-up excluded.
- `summary.json`: these numbers; every one can be recomputed from the CSV (whole-game latency = first call start to last call end in each run).
