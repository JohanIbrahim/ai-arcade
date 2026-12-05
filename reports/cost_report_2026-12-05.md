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

Compared with the earlier run in `reports/runs/20261205T023545Z-baseline/summary.json`:

| Game | Measure | Before | After |
|---|---|---|---|
| mystery | calls_avg | 5.0 | 5.0 |
| mystery | latency_game_avg | 9.783506 | 7.565366 |
| mystery | cost_game_avg | 0.000351425 | 0.000354075 |
| kitchen | calls_avg | 3.0 | 3.0 |
| kitchen | latency_game_avg | 16.127352 | 11.794253 |
| kitchen | cost_game_avg | 0.000481395 | 0.00052318 |
| quiz | calls_avg | 30.0 | 30.0 |
| quiz | latency_game_avg | 19.718056 | 16.45101 |
| quiz | cost_game_avg | 0.00158904 | 0.00113291 |

**The change:** the five quiz agents and the question writer ask the model for no hidden reasoning
(`reasoning_effort="none"` in `quiz/llm.py`, Decision 124). Both runs used OpenAI gpt-6-luna at $0.10 / $0.50 per
million input/output tokens.

**Note on this table:** the "after" run here (`20261205T090845Z-merged`) is the final code, which also contains the
immersive upgrade (Decisions 125-129: contestant profiles and a kitchen theme add a little prompt text). The clean
one-change measurement, where only Decision 124 differed, is `reports/runs/20261205T032916Z-after-quiz-no-reasoning/`
and `docs/NOTES/one-change.md`: quiz cost per game -34%, arcade cost per 1,000 games -22%.

**Why this step:** the baseline showed Quiz Showdown at about two thirds of the arcade's spend (30 model calls a
game), and about half of its output tokens were hidden reasoning, billed at five times the input price. Each quiz
agent only writes one short JSON answer, and code already decides the right answer and the points.

**Result on the final code (20 counted games per game, warm-up excluded):** quiz cost per game $0.00159 to $0.00113
and output tokens 2,171 to 1,138 a game, with reasoning tokens gone. The profiles added about 580 input tokens a
quiz game (5,056 to 5,639 against the clean after run). Real evals passed before and after, so the change was
worth keeping.

## Files

- `cost_report_2026-12-05.csv`: one row per model call, warm-up excluded.
- `summary.json`: these numbers; every one can be recomputed from the CSV (whole-game latency = first call start to last call end in each run).
