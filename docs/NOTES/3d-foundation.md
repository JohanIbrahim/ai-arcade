# 3D foundation (Prompt 18)

## Files

- **web/app/utils/gate.ts**: one pending command per game. A second command while one is running is refused, so a
  click and an Enter key cannot both send. A reset (new game, leaving the case) starts a new "epoch" so a late
  answer for the old game is thrown away. It never retries. Code owns: who may send, and which answers still count.
- **web/app/composables/useGameGate.ts**: keeps that gate on the Nuxt app (one per browser tab), not in a
  component. Switching 3D/Classic or changing quality cannot reset it or lose a request that is in flight.
- **web/app/composables/useMystery.ts**: the Mansion's one controller, now behind the gate. After an uncertain
  ask (the stream dropped), it re-reads the case with a GET and tells the player, instead of sending the
  question again. Text boxes clear only when the command really went through.
- **web/app/utils/graphics.ts** and **composables/useGraphics.ts**: the player's graphics choices (view, quality,
  motion, sound), checked and saved in localStorage; the Low/Medium/High caps on the drawing buffer (pixel ratio
  1 / 1.5 / 2 and a pixel ceiling).
- **web/app/scene/engine.ts**: the 3D engine every game will share. It owns the WebGL renderer, a camera that can
  orbit only inside limits (no panning, Reset returns to the start), picking (a click picks, a drag only moves the
  camera, disabled objects do nothing), one on-demand frame loop that draws nothing while idle or hidden, and
  cleanup of everything it created. It never makes a network request.
- **web/app/components/GameScene.client.vue**: the client-only box that loads the engine and a game's scene on
  demand (three.js is downloaded only then). It falls back to Classic when WebGL 2 is missing, the renderer
  fails, the GPU context is lost, or the scene takes over 10 seconds. Test hooks: `?gfx=fail`, `?gfx=stall`.
- **web/app/components/ViewControls.vue**: the 3D / Classic switch, quality, motion and Reset camera, plus
  "3D is off: <reason>" with Try 3D again.
- **web/app/scene/mystery.ts**: was **temporary prototype geometry** in this stage (plain slabs for the four public rooms, simple
  figures for the five public suspects, a desk for the case files). It exists to prove picking, focus, resize
  and fallback; Prompts 19-20 replace it with the finished manor.
- **web/tests/unit/*.test.ts**: Vitest tests for the gate and the preferences (`npm test` in `web/`).

## Checked in the real browser (Chromium 156, WebGL 2 on Intel Arc)

| Check | Result |
|---|---|
| Canvas click on a suspect | selects that suspect, focuses the question box, 0 API requests |
| Camera drag across a figure | camera orbits within its limits, nothing picked, 0 requests |
| 3D -> Classic -> 3D | canvas removed then exactly one back; same game ID, typed question and suspect kept; 0 requests |
| Room search and file search fired at the same instant | 1 POST sent, the second refused by the gate |
| `?gfx=fail` | Classic with the reason; the same case is playable |
| `?gfx=stall` | "Building the scene" while controls stay usable, Classic after 10 s |
| Real context loss (`WEBGL_lose_context`) | Classic with the reason, game kept |
| Three round trips lobby <-> mystery | exactly 1 canvas; 0 animation frames requested while idle |
| Drawing buffer | 817 x 486 for a 545 x 324 canvas at DPR 1.5 (Medium cap) |
| Lazy loading | three.js (two chunks, about 565 KB) is fetched only by a dynamic import from the scene |

## Limits

- The prototype is deliberately plain and dark; it is not the game's final look.
- 3D was opt-in during this stage; Prompt 19 made it the default once the Mansion was playable in 3D.
- A browser cannot cancel a POST on the server. If the player leaves the page while a command runs, the answer
  still lands in the shared state for that game; a new game resets the gate so a late answer cannot overwrite it.
