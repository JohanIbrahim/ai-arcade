# Immersive upgrade: text in the world, evidence, rounds and wagers

- mystery/data/evidence.json and case.ruling: list which found clue disproves which recorded statement. Code decides relevant / inconclusive / irrelevant and counts strikes; the model only speaks the admission. Three strikes (wrong accusations included) and the killer escapes.
- kitchen/rounds.py: one round per player with a theme, a saved basket and a 60-second timer that the server owns. It starts at "ready", submits the basket itself when time is up, and ends with no cooking if the basket is empty.
- quiz/rules.py (PROFILES, ai_wager, valid_wager, settle_final, champions): contestant personalities and the Final Wager. AI bets come from scores and risk only, bets stay hidden until all are in, and the final is settled once in code.
- gateway/proxy.py NO_MODEL_PATHS and results.py POINT_RANGE: plain-code actions (round, basket, wager) do not use the model budget, and results outside the new score ranges are refused.
- web/app/scene/surface.ts: draws text on canvas planes in the scene (title, tag, big line, wrapped lines, stars, pages). It only draws; it decides nothing.
- web/app/utils/mansionBoards.ts, kitchenBoards.ts, quizBoards.ts: turn the public game view into what each surface says. They are pure functions with unit tests, so no secret can reach a surface.
- web/app/utils/help.ts and useStageNotice.ts: the short how-to-play text for each game, and a notice line (with a 429 countdown) shown on the main surface instead of a toast.
- web/app/pages/games/*.vue: map picks to actions, place real input fields over the inspected surface, and play each effect once per server event (last_event.seq or round id). GameShell's hidden mirror reads new surface text to screen readers.
- web/app/composables/useArcadeAudio.ts: new cues (strike, thunder, star, urgent tick, lock) and quiet ambience beds, all following saved mute and volume.
