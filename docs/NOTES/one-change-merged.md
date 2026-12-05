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
