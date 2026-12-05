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

Compared with the earlier run in `reports/runs/20261205T023545Z-baseline/summary.json`:

| Game | Measure | Before | After |
|---|---|---|---|
| mystery | calls_avg | 5.0 | 5.0 |
| mystery | latency_game_avg | 9.783506 | 7.395402 |
| mystery | cost_game_avg | 0.000351425 | 0.000355075 |
| kitchen | calls_avg | 3.0 | 3.0 |
| kitchen | latency_game_avg | 16.127352 | 10.89528 |
| kitchen | cost_game_avg | 0.000481395 | 0.000496225 |
| quiz | calls_avg | 30.0 | 30.0 |
| quiz | latency_game_avg | 19.718056 | 15.039405 |
| quiz | cost_game_avg | 0.00158904 | 0.00104821 |

**The change:** the five quiz agents and the question writer now ask the model for no hidden reasoning
(`reasoning_effort="none"` in `quiz/llm.py`, Decision 124). Everything else, including the prompts, the model and
the game rules, stayed the same; both runs used OpenAI gpt-6-luna at $0.10 / $0.50 per million input/output tokens.

**Why this step:** the baseline (`reports/runs/20261205T023545Z-baseline/`) showed Quiz Showdown at about two
thirds of the arcade's spend (30 model calls a game), and its output tokens, which cost five times input, were
about half hidden reasoning (18,854 reasoning tokens over the 20 counted games). Each quiz agent only writes one
short JSON answer, so the reasoning bought nothing the code does not already check.

**Result (20 counted games per game, warm-up excluded):** quiz output tokens fell from 2,171 to 1,085 a game
(-50%, reasoning tokens 18,854 to 0), quiz cost from $0.00159 to $0.00105 a game (-34%), and the arcade's
estimated cost per 1,000 games from $0.81 to $0.63 (-22%). Quiz whole-game time fell from 19.7 s to 15.0 s and the
average quiz call from 1.52 s to 1.26 s; the unchanged Mansion and Fridge Wars were also faster in the second run
(9.8 to 7.4 s, 16.1 to 10.9 s), so part of the time difference is the provider's speed on the day, while the token
and cost saving comes from the provider's own counts. Real evals passed before and after (3 repeats each, attacks
100%), so it was worth it: the same game for about a third less money.

## Files

- `cost_report_2026-12-05.csv`: one row per model call, warm-up excluded.
- `summary.json`: these numbers; every one can be recomputed from the CSV (whole-game latency = first call start to last call end in each run).
