# Cost and latency report, 2026-12-05

Provider `openai`, model `gpt-6-luna`. Prices per million tokens: input $0.1, output $0.5. 20 counted runs per game after 1 warm-up run(s) (not counted). Percentiles use the nearest-rank method.

**Usage unknown for 1 call(s):** the provider returned no token counts, so their token and cost cells are blank and they add nothing to the totals below.

Run `20261205T023545Z-baseline` (all files and the meta.json sidecar: `reports/runs/20261205T023545Z-baseline/`).

## mystery

| Measure | Value |
|---|---|
| Runs counted | 20 |
| Model calls per game | average 5.00, maximum 5 |
| Latency per call (s) | average 1.926, p50 1.478, p95 4.459 |
| Latency per player action (s) | p50 1.143, p95 2.652 |
| Latency per whole game (s) | average 9.784, p95 20.129 |
| Tokens per game | input 875, output 528 (average) |
| Cost per game | average $0.0004, most expensive run $0.0004 |
| Error and retry rate | errors 0.0% of calls, retries 0.0% of calls |

## kitchen

| Measure | Value |
|---|---|
| Runs counted | 20 |
| Model calls per game | average 3.00, maximum 3 |
| Latency per call (s) | average 3.881, p50 2.417, p95 5.916 |
| Latency per player action (s) | p50 16.806, p95 17.801 |
| Latency per whole game (s) | average 16.127, p95 15.402 |
| Tokens per game | input 2054, output 552 (average) |
| Cost per game | average $0.0005, most expensive run $0.0005 |
| Error and retry rate | errors 1.7% of calls, retries 1.7% of calls |

## quiz

| Measure | Value |
|---|---|
| Runs counted | 20 |
| Model calls per game | average 30.00, maximum 30 |
| Latency per call (s) | average 1.515, p50 1.432, p95 1.989 |
| Latency per player action (s) | p50 1.720, p95 2.369 |
| Latency per whole game (s) | average 19.718, p95 21.839 |
| Tokens per game | input 5034, output 2171 (average) |
| Cost per game | average $0.0016, most expensive run $0.0017 |
| Error and retry rate | errors 0.0% of calls, retries 0.0% of calls |

## Whole arcade

| Measure | Value |
|---|---|
| Model calls per game (all games) | average 12.67 |
| Cost per game (all games) | average $0.0008 |
| Estimated cost per 100 games | $0.0807 |
| Estimated cost per 1,000 games | $0.8073 |
| Error rate | 0.1% of calls |

## What this means

If players finish 1,000 games, spread evenly over the three games, the model bill would be about $0.8073 (about $0.0807 per 100 games). Mystery costs $0.0004, Fridge Wars $0.0005 and Quiz Showdown $0.0016 per game on average.

The step that costs the most is `writer` in quiz: 17% of all money spent in this report.

## One change to cut cost or latency

[STUDENT TO FILL] Pick one change (a cheaper model for a simple step such as the quiz host or the mystery narrator, a shorter prompt, parallel calls, or caching), make it, run `python report.py --runs 20 --yes --baseline reports/summary.json` again (copy the old summary first) and the table of before and after appears here.

## Files

- `cost_report_2026-12-05.csv`: one row per model call, warm-up excluded.
- `summary.json`: these numbers; every one can be recomputed from the CSV (whole-game latency = first call start to last call end in each run).
