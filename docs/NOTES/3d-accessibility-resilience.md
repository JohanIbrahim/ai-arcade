# Stage 24: accessibility and interrupted play

Classic view was removed by the user's redesign request (Decision 119), so "fallback" here means: the HTML panel
keeps every action playable and the stage shows Retry when graphics fail.

- **web/app/utils/session.ts** + **useAuth.ts** + **account.vue**: sign-out, sign-out-everywhere and account
  deletion forget the previous player's games (Nuxt state, saved game ids, pending command ownership via a gate
  reset). The browser also remembers which account owns the saved ids (`arcade.owner`, a public Game ID): a
  different account signing in starts clean. The server still checks ownership of every id.
- **web/app/pages/games/mystery.vue**: the transcript is no longer a live region (it would read every streamed
  word); a hidden status announces each finished line once.
- **web/app/components/GameShell.vue**: Escape closes the settings menu (focus back on Settings), the help card
  (focus back on Help) and, on phones, the open sheet; dialogs keep their own Escape. After Retry 3D, focus goes
  to the stage instead of being lost.
- **web/app/assets/main.css**: on touch screens buttons and inputs are at least 44 px high (small ones 40 px); a
  design target, not a standards claim. No transitions with reduced motion. The games have no sound, so there is
  no mute control.

| Check (practice model, built-in browser) | Result |
|---|---|
| Different account on this browser (owner changed, reload) | the 3 saved ids removed; lobby shows Play, not Resume |
| 429 with Retry-After on a quiz command | notice keeps "Try again in 42 seconds"; 1 request, nothing replayed |
| Quality change + context loss during a cooking job | 1 order POST, 2 status GETs, order served; Retry 3D rebuilt the scene, focus on the stage |
| Context loss during a quiz round | countdown continued, answers enabled (redesign check) |
| Escape on help card / settings menu | closed, focus returned to the opener |
| Keyboard order in the shell | back, Help, Settings, Reset camera, Fullscreen, panel toggle, then the panel |
| Offline game service (health state set to down) | message on the stage with Check again |

Manual / not verified: a real sign-out followed by another account's sign-in (same function as the checked
owner path, not exercised end to end), screen readers, real touch devices, WCAG conformance.
