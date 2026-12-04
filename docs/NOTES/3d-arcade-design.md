# Stage 23: one arcade design (on top of the redesign)

Most of the design came with the redesign (docs/NOTES/3d-redesign.md): theme tokens, the game shell, a colour per
game, lobby cards with local scene captures, real service status, Play/Resume and leaderboard links. This stage
added what was still missing:

- **web/app/components/GameShell.vue**: a short "How to play" card per game with the real controls, shown on the
  first visit, closed with "Got it" or Escape and reopened with Help. It explains only: no game or timed round
  starts because of it. An "offline right now" message (from the existing health check) sits on the stage with
  Check again when a game's service is down.
- **web/app/assets/main.css**: long generated text wraps (`overflow-wrap: anywhere`) and stays selectable; links,
  menus and the stage get the same visible focus ring as buttons.
- Sign-in, account and reset pages keep their routes and behaviour; they use the theme and load no 3D code
  (checked: no canvas and no scene chunk on /account).

Checked in the built-in browser at 1440x900 and 375x812: help card shows once, Escape/Got it close it and focus
returns to Help; offline message shown when the health state says the game is down; no overlap of the bar,
stage and panel. Not checked: real phones, other browsers.
