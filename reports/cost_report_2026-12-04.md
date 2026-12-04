# Cost and latency report, 2026-12-04

Provider `openai`, model `gpt-6-luna`. Prices per million tokens: input $0.1, output $0.5. 20 counted runs per game after 1 warm-up run(s) (not counted). Percentiles use the nearest-rank method.

## mystery

| Measure | Value |
|---|---|
| Runs counted | 20 |
| Model calls per game | average 5.00, maximum 5 |
| Latency per call (s) | average 1.734, p50 1.701, p95 2.297 |
| Latency per player action (s) | p50 1.387, p95 2.251 |
| Latency per whole game (s) | average 8.720, p95 9.540 |
| Tokens per game | input 875, output 525 (average) |
| Cost per game | average $0.0004, most expensive run $0.0004 |
| Error and retry rate | errors 0.0% of calls, retries 0.0% of calls |

## kitchen

| Measure | Value |
|---|---|
| Runs counted | 20 |
| Model calls per game | average 3.00, maximum 3 |
| Latency per call (s) | average 3.583, p50 2.725, p95 6.628 |
| Latency per player action (s) | p50 12.543, p95 15.020 |
| Latency per whole game (s) | average 12.174, p95 13.318 |
| Tokens per game | input 2075, output 576 (average) |
| Cost per game | average $0.0005, most expensive run $0.0005 |
| Error and retry rate | errors 0.0% of calls, retries 0.0% of calls |

## quiz

| Measure | Value |
|---|---|
| Runs counted | 20 |
| Model calls per game | average 30.00, maximum 30 |
| Latency per call (s) | average 1.879, p50 1.761, p95 2.676 |
| Latency per player action (s) | p50 2.012, p95 2.918 |
| Latency per whole game (s) | average 23.416, p95 26.464 |
| Tokens per game | input 5066, output 2223 (average) |
| Cost per game | average $0.0016, most expensive run $0.0017 |
| Error and retry rate | errors 0.0% of calls, retries 0.0% of calls |

## Whole arcade

| Measure | Value |
|---|---|
| Model calls per game (all games) | average 12.67 |
| Cost per game (all games) | average $0.0008 |
| Estimated cost per 100 games | $0.0821 |
| Estimated cost per 1,000 games | $0.8213 |
| Error rate | 0.0% of calls |

## What this means

If players finish 1,000 games, spread evenly over the three games, the model bill would be about $0.8213 (about $0.0821 per 100 games). Mystery costs $0.0004, Fridge Wars $0.0005 and Quiz Showdown $0.0016 per game on average.

The step that costs the most is `writer` in quiz: 17% of all money spent in this report.

## One change to cut cost or latency

[STUDENT TO FILL] Pick one change (a cheaper model for a simple step such as the quiz host or the mystery narrator, a shorter prompt, parallel calls, or caching), make it, run `python report.py --runs 20 --yes --baseline reports/summary.json` again (copy the old summary first) and the table of before and after appears here.

## Files

- `cost_report_2026-12-04.csv`: one row per model call, warm-up excluded.
- `summary.json`: these numbers; every one can be recomputed from the CSV (whole-game latency = first call start to last call end in each run).
