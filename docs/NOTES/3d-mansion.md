# Midnight Mansion in 3D (Prompt 19)

## Files

- **web/app/scene/mystery.ts**: the manor, built only from the public game view. Four rooms around a hall,
  furnished from the room's public name (study, conservatory, library, cellar), five suspect figures told apart
  by coat colour, shape and hat (by list position, never by anything secret), and the case-file desk. A gold
  outline shows what is selected. An evidence marker appears in a room only after the server says it was
  searched; it means "searched here", the clue text itself is in the HTML notebook. Code owns nothing of the
  game here: it draws state and turns clicks into selections.
- **web/app/pages/games/mystery.vue**: the playable loop. Objective and status at the top (questions left,
  rooms searched, clues, the running command). Clicking a suspect selects them and focuses the question box;
  clicking a room selects it and shows "Search the <room>" (the only thing that searches); the desk focuses the
  case-file search. Accusation is a dialog (focus moves in, Escape or Cancel returns focus to Accuse), then the
  server's "Are you sure?" card, which focuses the safe "No, step back". The verdict text and the leaderboard
  come from the server. Classic view keeps the same panels and state.
- **web/app/composables/useMystery.ts**: if a search, file search, accusation or confirmation loses its reply
  (connection drop, 502, 504), the controller does not resend it: it re-reads the case with one GET and tells
  the player the case shown is up to date.
- **web/app/utils/graphics.ts**: 3D is now the default view (Classic stays one click away and is used
  automatically when 3D cannot run).

## Checked in the real browser (practice model)

| Step | Result |
|---|---|
| Open the page with a saved case | resumed it (GET), no new case |
| Click a suspect on the canvas | selected, question box focused, 0 requests |
| Click the Library floor | room selected, "Search the Library" shown, 0 requests |
| Search the Library | 1 POST; the clue text from the reply is in the notebook; marker appears |
| Ask a question | 1 POST to ask/stream, answer streamed, 1 question used, text box cleared |
| Case files desk -> "time of death" | 1 POST; answer with its sources |
| Accuse -> Escape | dialog closed, focus back on Accuse, 0 requests |
| Accuse -> No, step back | status back to active |
| Accuse -> reload page -> card still there | the server's interrupt resumed, inputs locked |
| Accuse -> Yes | server verdict shown and focused, leaderboard refreshed |
| Search reply lost on the way back | not resent; 1 GET; Study shown as searched with its clues |
| 3D -> Classic -> 3D | same state, 0 requests, 1 canvas |

Screenshot: docs/screenshots/3d/mansion_stage19.jpg.

## Limits

- Furniture is chosen from words in the public room name; an unknown room name gets a plain parlour set.
- Hover labels, transitions and sound come in Prompt 20.
