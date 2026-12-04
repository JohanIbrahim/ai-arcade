# 3D upgrade: acceptance (Prompt 26)

## Scope

All three games are upgraded: Midnight Mansion, Fridge Wars and Quiz Showdown. Stages 17-26 are complete. The
user's redesign request replaced the Classic view / 2D fallback with one game shell: a large 3D stage plus the HTML
panel, and Retry when graphics fail (Decision 119). Where Prompts 24 and 26 ask for Classic view, this is what
stands instead.

**Changed after this acceptance (stages 27-29, see `docs/3D_PROGRESS.md`):** the HTML panel was removed and every
game is played in the scene with anchored cards (Decision 121); WASD walking and E were added in the Mansion and
the kitchen (`web/app/scene/walker.ts`) with procedural textures (`web/app/scene/textures.ts`); and app
fullscreen was removed with `useFullscreen` (Decision 122). The lists below describe the state at stage 26 and
are corrected where they would mislead.

| Commit | What |
|---|---|
| b704b44 | Stage 17: audit, plan, rules, progress |
| d2135b1 | Stages 18-19: shared 3D foundation, playable 3D Mansion |
| a7bdf44 | Stage 20: Mansion polish |
| 2eea14f | Fullscreen / windowed play |
| ac7a5e9 | Stage 21: Fridge Wars kitchen |
| 9b38ad1 | Stage 22: Quiz Showdown studio |
| f04caf6 | Redesign: one game shell, large stage, Classic removed |
| 3e81c83 | Stages 23-24: design and accessibility/resilience |
| 3246111 | Stage 25: performance and assets |
| (this commit) | Stage 26: bundle secrecy test, docs, acceptance |

## Files and contracts

- **New dependencies:** `three` 0.187 (runtime), plus `@types/three` and `vitest` (dev only). No other packages.
- **Web only:**
  - `web/app/scene/*` holds the procedural scenes and the engine.
  - `web/app/components/GameShell.vue` and `GameScene.client.vue` are new.
  - Controllers: `useMystery`, `useKitchen`, `useQuiz`, with `useGameGate` and `utils/gate.ts`.
  - Settings and session: `useGraphics` and `utils/session.ts` (`useFullscreen` existed until stage 29).
  - Lobby images: `web/public/images`.
  - Config: `nuxt.config.ts` (pre-compressed static files).
- **Unchanged:** the backend, API routes, cookies, report/eval schemas, the game rules and model usage.
- **Saved browser settings:**
  - `arcade.graphics` (quality, motion, sound, volume; fullscreen was dropped in stage 29) and `arcade.intro.<game>`.
  - `arcade.owner`, the public Game ID owning the saved game ids.

## Commands and results

Run on 2026-12-04 with the practice model. Each service ran in its own venv, from its own folder.

| Command | Result |
|---|---|
| `gateway`: `.venv\Scripts\python -m pytest` | 96 passed |
| `mystery` | 40 passed |
| `kitchen` | 66 passed |
| `quiz` | 44 passed |
| Root: `.venv\Scripts\python -m pytest` (shared, system, attacks) | 223 passed in 3 min 30 s |
| New: `tests/system/test_web_bundle_secrecy.py` (added after the root run started) | 2 passed |
| `python evals/run.py --model fake --results-dir <scratch>` | PASS for all games: mystery 28/28, kitchen 27/27, quiz 27/27. The output went to a scratch folder so the committed `evals/results/2026-12-04.json` was left as it was. |
| `python scripts/scan_secrets.py` | No secrets in the tree or the history |
| `python scripts/selfcheck.py` | Exit 1; the failures predate the 3D work (see below) |
| `web`: `npm test` (vitest) | 14 passed |
| `web`: `nuxi build` | Built with no errors (also run by every start) |

Selfcheck's failures predate the 3D work and are hand-in items for the student:
- the `[STUDENT TO FILL]` sections in README.md and SECURITY.md;
- the two HTTP capture screenshots;
- `reports/` from a real-model `report.py` run.

The 3D work changed none of these. Selfcheck also warns that the latest eval results come from the practice
model.

## Browser evidence

All runs used the practice model in the built-in browser pane, at 1440x900 unless noted. The GPU was an Intel Arc
(real hardware).

| Check | Result | Where |
|---|---|---|
| Canvas click = HTML action | **Mansion:** Library and Dr. Julian Crane selected by click.<br>**Kitchen:** tomato and lemon added to the same list, 0 requests.<br>**Quiz:** pad B sent `{"choice":1}`, one POST. | this stage, 3d-redesign.md |
| Full playthroughs | **Quiz:** 5 rounds, 16 POSTs (start, 5 next, 5 answers, 5 reveals); the leaderboard rose to 30 over 2 games.<br>**Mansion:** accusation and confirm, verdict focused, case lost (a win was verified in stage 19).<br>**Kitchen:** served (stage 21 and this stage). | NOTES/3d-*.md |
| Refusal, late answer, 409, lost reply | All verified in stages 19-22. | 3d-kitchen.md, 3d-quiz.md, 3d-mansion.md |
| Graphics failure | **Quiz:** context lost mid-round; the countdown kept running and answers stayed enabled.<br>**Kitchen:** context lost while cooking; 1 POST, order served.<br>**Both:** Retry 3D rebuilt the scene. | 3d-redesign.md, 3d-accessibility-resilience.md |
| Account safety | When a different account appears, the saved game ids are cleared and the lobby shows Play. | 3d-accessibility-resilience.md |
| 429 with Retry-After | The notice keeps the wait time; 1 request, nothing replayed. | same |
| Lobby | No three.js loaded and no requests outside localhost; the images load. | 3D_PERFORMANCE.md |
| Performance | 60 FPS (vsync) in all games at Medium; renderer counts stable over 10 route round trips. | 3D_PERFORMANCE.md |
| Screenshots | Desktop and mobile shots of the lobby, the Mansion, the Kitchen and the Quiz failure state. | docs/screenshots/3d/redesign_*.jpg |

## Not run or not verified

| Check | Why | How to run it |
|---|---|---|
| Phones, tablets, other GPUs, Firefox and Safari | Not available. | Open the LAN URL on a device. Use `?gfx=bench` for the numbers. |
| Screen readers, WCAG | Not tested. Status regions and labels exist, but no conformance is claimed. | NVDA or VoiceOver walkthrough. |
| Docker and the Player bundle with the network blocked | Not run in this session. The manifests copy `web/.output`, which contains every asset. | `docker compose up`, or `python scripts/build_player.py`, then play offline. |
| Real model | Not allowed without your request. | `python evals/run.py --model real` (costs money). |
| TypeScript type check | `vue-tsc` is not installed (pre-existing gap). | Add `vue-tsc` and run `nuxi typecheck`. |
| Sign-out followed by another account's sign-in, end to end | Only the account-switch path was run. Sign-out uses the same clearing function. | Sign out, sign in as a second account, then open the lobby. |

## Unresolved issues with a practical effect

- **Mansion shadows:** resolved in stage 27: 99 draw calls with the shadow pass (was 223), Decision 120.
- **Kitchen orders:** the kitchen cannot reconcile an uncertain `POST orders` except through the service's 409
  for an active job (pre-existing, documented).

## Manual review checklist

1. Run `python scripts/start.py --practice` and sign in.
2. **Lobby:** three cards with pictures; Play or Resume.
3. **Mansion:**
   1. Click a suspect, ask a question, select a room and search it.
   2. Hide the panel; the stage gets wider and clicks still select.
   3. Accuse, then press Esc; focus returns to Accuse.
4. **Kitchen:** tap fridge items, then Cook; the stations follow the stages and the dish appears in the panel.
5. **Quiz:**
   1. Start; answer with a pad.
   2. Open `?gfx=fail` mid-game: Retry appears and the game goes on.
6. **Phone** (375x812): the sheet opens and closes, and buttons are at least 40-44 px high.
7. **Settings:** Quality Low/High changes sharpness; reduced Motion removes the transitions.

## Rollback

Each stage is a separate commit (table above). To undo without rewriting history:

```
git revert --no-edit <commit>
```

Revert from the newest commit down. Reverting f04caf6 and later brings back the Classic view of stage 22. Reverting
every 3D commit back to b704b44 restores the pre-3D pages. Nothing in the backend or the data needs to change.
