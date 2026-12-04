# Redesign: larger 3D stage, one game shell, no Classic view

- **web/app/components/GameShell.vue**: the frame of every game page. A compact bar (back, title, live HUD slot,
  Settings menu with quality and motion, Reset camera, Fullscreen, panel toggle), the 3D stage as the main area,
  and the game's HTML panel beside it or, on phones, as a bottom sheet. It is also the fullscreen element, so the
  panel and dialogs go fullscreen with the stage. If the 3D stage fails it shows the reason and "Retry 3D".
- **web/app/composables/useGraphics.ts**: saved settings (quality, motion, sound, fullscreen) plus the current
  graphics failure. `reportFailure` stores the reason; `retry` clears it so the scene is built again. Neither
  touches the game, its pending request or a countdown.
- **web/app/pages/games/*.vue**: each page fills the shell's slots: `hud` (badges), `stage` (GameScene), `panel`
  (every HTML control, evidence and question). The game controllers and their request gate are unchanged.
- **web/app/pages/index.vue** and **web/public/images/**: lobby cards with a capture of each scene, a short
  description, Play or Resume (Resume when this browser remembers a game id) and the leaderboard.
- **web/app/assets/main.css**: one theme (layered surfaces, display type, polished buttons, a colour per game),
  the shell grid (stage about `100dvh - 8.2rem`, panel 320-380 px), the phone sheet, and no transitions when the
  player or the system asks for reduced motion. **scene/engine.ts** gains `camera.wideAspect` so the wide kitchen
  is never cropped on a taller stage.

## Checks (practice model, built-in browser)

| Check | Result |
|---|---|
| Stage size 1440x900 | stage 1013x778 with the panel, 1389x777 hidden; drawing buffer follows at the capped ratio |
| Picking after resizing (594 px wide) | Library and Dr. Julian Crane selected by click |
| Phone 375x812 | sheet collapsed at first, opens to at most 52% of the height and scrolls |
| Fullscreen (scripted stand-in) | stage 825 px high; preference saved, cleared by Exit; focus back on the toggle |
| Accusation dialog | opens inside the shell, focus in the first field, Escape returns focus to Accuse |
| Context loss mid-round (quiz) | Retry message in the stage; countdown kept running (6 -> 3 s); answers enabled; Retry rebuilt the scene, same round |
| Double click on an answer | one POST |

Not verified: real browser fullscreen (the pane never grants it), real phones and GPUs, screen readers.
