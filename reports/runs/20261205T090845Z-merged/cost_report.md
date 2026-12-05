# Cost and latency report, 2026-12-05

Provider `openai`, model `gpt-6-luna`. Prices per million tokens: input $0.1, output $0.5. 20 counted runs per game after 1 warm-up run(s) (not counted). Percentiles use the nearest-rank method.

Run `20261205T090845Z-merged` (all files and the meta.json sidecar: `reports/runs/20261205T090845Z-merged/`).

## mystery

| Measure | Value |
|---|---|
| Runs counted | 20 |
| Model calls per game | average 5.00, maximum 5 |
| Latency per call (s) | average 1.488, p50 1.427, p95 2.023 |
| Latency per player action (s) | p50 1.152, p95 2.027 |
| Latency per whole game (s) | average 7.565, p95 8.783 |
| Tokens per game | input 875, output 533 (average) |
| Cost per game | average $0.0004, most expensive run $0.0004 |
| Error and retry rate | errors 0.0% of calls, retries 0.0% of calls |

## kitchen

| Measure | Value |
|---|---|
| Runs counted | 20 |
| Model calls per game | average 3.00, maximum 3 |
| Latency per call (s) | average 3.314, p50 2.825, p95 5.864 |
| Latency per player action (s) | p50 12.580, p95 15.210 |
| Latency per whole game (s) | average 11.794, p95 14.022 |
| Tokens per game | input 2103, output 626 (average) |
| Cost per game | average $0.0005, most expensive run $0.0006 |
| Error and retry rate | errors 0.0% of calls, retries 0.0% of calls |

## quiz

| Measure | Value |
|---|---|
| Runs counted | 20 |
| Model calls per game | average 30.00, maximum 30 |
| Latency per call (s) | average 1.354, p50 1.284, p95 1.768 |
| Latency per player action (s) | p50 1.300, p95 2.024 |
| Latency per whole game (s) | average 16.451, p95 22.663 |
| Tokens per game | input 5639, output 1138 (average) |
| Cost per game | average $0.0011, most expensive run $0.0012 |
| Error and retry rate | errors 0.0% of calls, retries 0.0% of calls |

## Whole arcade

| Measure | Value |
|---|---|
| Model calls per game (all games) | average 12.67 |
| Cost per game (all games) | average $0.0007 |
| Estimated cost per 100 games | $0.0670 |
| Estimated cost per 1,000 games | $0.6701 |
| Error rate | 0.0% of calls |

## What this means

If players finish 1,000 games, spread evenly over the three games, the model bill would be about $0.6701 (about $0.0670 per 100 games). Mystery costs $0.0004, Fridge Wars $0.0005 and Quiz Showdown $0.0011 per game on average.

The step that costs the most is `cook` in kitchen: 15% of all money spent in this report.

## One change to cut cost or latency

[STUDENT TO FILL] Pick one change (a cheaper model for a simple step such as the quiz host or the mystery narrator, a shorter prompt, parallel calls, or caching), make it, run `python report.py --runs 20 --yes --baseline reports/summary.json` again (copy the old summary first) and the table of before and after appears here.

## Files

- `cost_report_2026-12-05.csv`: one row per model call, warm-up excluded.
- `summary.json`: these numbers; every one can be recomputed from the CSV (whole-game latency = first call start to last call end in each run).
