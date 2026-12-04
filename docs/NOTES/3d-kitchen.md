# Fridge Wars in 3D (Prompt 21)

## Files

- **web/app/scene/kitchen.ts**: an original low-poly kitchen line, left to right: open fridge with pantry
  shelves, ingredient tray, preparation counter (pantry inspector), stove (chef), plating, judging table
  (critic). The tray shows exactly the ingredient list; a typed ingredient with no prop becomes a jar labelled
  with the player's own text. The station for the stage the service reports lights up; steam, the moving
  magnifier and the bell are looks only. The plate shows a dish only when the status is served and a red cross
  when refused. No percentage progress, no timer, no client score.
- **web/app/utils/pantry.ts**: the twelve pantry props (also the quick-add buttons in both views). Typed
  ingredients are never limited to this list. Kept out of scene/ so the page does not load three.js.
- **web/app/composables/useKitchen.ts**: one order through the game gate (a double press sends one). Polling:
  one GET at a time, 1.5 s for the first 20 checks then 3 s, Retry-After on 429, backoff on network errors and
  "Check again" after 6 in a row, paused while the tab is hidden and one read on return, at most 300 checks.
  A lost reply to the order POST is never resent: the page explains it cannot know (the service has no "list
  my orders"), and a later Cook while a dish cooks gets the service's 409.
- **web/app/pages/games/kitchen.vue**: both views share the list, allergies and servings (kept in useState, so
  switching views or fullscreen keeps them). Clicking a pantry prop or the HTML pantry button toggles the same
  item; clicking a tray item takes it back; stations only move focus. The result shows the real stages (a stage
  that never ran is struck through), the attempt number, what the pantry check set aside, the refusal reason,
  the recipe, the critic's score and comments, and the attempts table, all from the service.

## Checked in the real browser (practice model)

| Case | Result |
|---|---|
| Click the tomato in the 3D fridge | added to the form list and the tray; 0 requests |
| Pantry buttons + typed "dragonfruit" | same list; dragonfruit drawn as a labelled jar |
| Cook pressed twice | 1 POST; GETs about 1.8 s apart; stopped at "served"; critic 8/10; dish on the plate |
| tomato, cheese, soap avoiding dairy | served; "set aside: cheese, soap. Used: tomato." (from the service's `usable`) |
| cheese only avoiding dairy | refused by the service: "found nothing safe to cook with"; cooking/judging struck through |
| Another order already cooking | the service's 409 message shown; the form kept |
| Order reply lost on the way back | not resent; uncertainty explained; the form kept |
| Tab hidden during an order | no GET while hidden; one GET on return showed the final state |
| 3D -> Classic -> 3D during an order | 0 requests; the same order; 1 canvas |
| Reload | the saved order resumed with a GET |
| Lazy loading | kitchen page chunk 13 KB without three.js |

Kitchen service suite: 66 passed (backend unchanged). `npm test`: 12 passed. Screenshot:
docs/screenshots/3d/kitchen_stage21_served.jpg.

## Limits

- The practice model finishes in about 2 seconds, so a poll usually sees only "inspecting" before the final
  state; the cooking and judging stations light up only when a slower (real) model is used. Retry-After and the
  error backoff were checked by reading the code, not observed.
- A critic retry cannot be produced with the practice model (it always scores 8); the attempts table shows
  whatever rounds the service returns.
- Pre-existing: no "list my orders" endpoint, so an uncertain order cannot be reconciled except through the 409.
