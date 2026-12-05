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
