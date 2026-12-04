# Quiz Showdown in 3D (Prompt 22)

## Files

- **web/app/scene/quiz.ts**: an original low-poly game-show studio: a stage screen, a host lectern, your podium
  centre front, Rookie, the Professor and the Joker (the names in the service's `scores`) in a row behind, and
  four answer pads A-D in the server's original option order. The pads carry the option index only; nothing in
  the scene knows the answer. While asking, your pick shows in neutral blue ("locked in"). Green/red pads and each
  contestant's pick card appear only from the server's reveal (the last history entry). No animation sends a
  command; the scene draws only when something changes.
- **web/app/composables/useQuiz.ts**: every command (start, next, answer, finish) goes through the game's gate,
  so a double click or click + Enter sends once. If a reply is lost (network, 502, 504) the game is re-read with a
  GET, never re-sent. The countdown is a deadline on the browser's monotonic clock, set only from a server reply
  (`seconds_left`); remounts, view switches, quality changes, fullscreen and animations cannot reset it. On
  return to a hidden tab, one GET takes the server's figure again.
- **web/app/utils/timing.ts**: the countdown arithmetic, with unit tests (tests/unit/timing.test.ts).
- **web/app/pages/games/quiz.vue**: the question and all four options are plain HTML the moment the reply
  arrives; the pads and the HTML buttons call the same answer. "First/Next question" waits until the studio is
  drawn or Classic is in use (a failed or stalled scene switches to Classic, so this never blocks play).

## Timing: verified versus limits

Verified in the real browser (practice model):

| Check | Result |
|---|---|
| Question shown in HTML after pressing First question | 314 ms (includes the server's reply) |
| Double click on 3D pad C | 1 POST `{"choice": 2}`; pad C = option index 2 (Mars) |
| Classic -> 3D -> quality Low -> tab hidden 3 s -> visible | countdown 13 -> 5 over 7.1 s, never reset; 1 GET on return |
| Answer after 34 s | sent once; the server marked it late ("too late, it scores 0"); the reveal shows "(late)" |
| Reveal pressed twice | 1 POST; colours, picks and scores only after its reply |
| GPU context lost mid-round | Classic within about a second; countdown continued (29 -> 28); 1 answer sent |
| Session expired during the round | the answer got 401, the session refreshed once, the answer was sent once more (the server rejects a 401 before doing anything) |
| Full 5-round game | final scoreboard from the server; leaderboard rank shown |

Contract limit (documented, not changed): `seconds_left` is whole seconds rounded by the server, so the shown
countdown can be up to about half a second off, plus network time. The server alone decides validity with a 2 s
grace, which covers this. No backend field was added.

Quiz service suite: 44 passed (backend unchanged). `npm test`: 14 passed. Screenshot:
docs/screenshots/3d/quiz_stage22_reveal.jpg.
