# Cost and latency report, 2026-12-05

Provider `openai`, model `gpt-6-luna`. Prices per million tokens: input $0.1, output $0.5. 20 counted runs per game after 1 warm-up run(s) (not counted). Percentiles use the nearest-rank method.

Run `20261205T032916Z-after-quiz-no-reasoning` (all files and the meta.json sidecar: `reports/runs/20261205T032916Z-after-quiz-no-reasoning/`).

## mystery

| Measure | Value |
|---|---|
| Runs counted | 20 |
| Model calls per game | average 5.00, maximum 5 |
| Latency per call (s) | average 1.466, p50 1.463, p95 1.985 |
| Latency per player action (s) | p50 1.069, p95 1.961 |
| Latency per whole game (s) | average 7.395, p95 8.368 |
| Tokens per game | input 875, output 535 (average) |
| Cost per game | average $0.0004, most expensive run $0.0004 |
| Error and retry rate | errors 0.0% of calls, retries 0.0% of calls |

## kitchen

| Measure | Value |
|---|---|
| Runs counted | 20 |
| Model calls per game | average 3.00, maximum 3 |
| Latency per call (s) | average 3.083, p50 2.526, p95 5.828 |
| Latency per player action (s) | p50 11.790, p95 13.013 |
| Latency per whole game (s) | average 10.895, p95 11.958 |
| Tokens per game | input 2080, output 576 (average) |
| Cost per game | average $0.0005, most expensive run $0.0006 |
| Error and retry rate | errors 0.0% of calls, retries 0.0% of calls |

## quiz

| Measure | Value |
|---|---|
| Runs counted | 20 |
| Model calls per game | average 30.00, maximum 30 |
| Latency per call (s) | average 1.258, p50 1.249, p95 1.574 |
| Latency per player action (s) | p50 1.357, p95 1.835 |
| Latency per whole game (s) | average 15.039, p95 16.092 |
| Tokens per game | input 5056, output 1085 (average) |
| Cost per game | average $0.0010, most expensive run $0.0011 |
| Error and retry rate | errors 0.0% of calls, retries 0.0% of calls |

## Whole arcade

| Measure | Value |
|---|---|
| Model calls per game (all games) | average 12.67 |
| Cost per game (all games) | average $0.0006 |
| Estimated cost per 100 games | $0.0633 |
| Estimated cost per 1,000 games | $0.6332 |
| Error rate | 0.0% of calls |

## What this means

If players finish 1,000 games, spread evenly over the three games, the model bill would be about $0.6332 (about $0.0633 per 100 games). Mystery costs $0.0004, Fridge Wars $0.0005 and Quiz Showdown $0.0010 per game on average.

The step that costs the most is `cook` in kitchen: 16% of all money spent in this report.

## One change to cut cost or latency

[STUDENT TO FILL] Pick one change (a cheaper model for a simple step such as the quiz host or the mystery narrator, a shorter prompt, parallel calls, or caching), make it, run `python report.py --runs 20 --yes --baseline reports/summary.json` again (copy the old summary first) and the table of before and after appears here.

## Files

- `cost_report_2026-12-05.csv`: one row per model call, warm-up excluded.
- `summary.json`: these numbers; every one can be recomputed from the CSV (whole-game latency = first call start to last call end in each run).
