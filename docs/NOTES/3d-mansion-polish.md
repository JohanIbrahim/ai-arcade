# Midnight Mansion polish (Prompt 20)

## Files

- **web/app/scene/mystery.ts**: more deliberate props (a study fireplace with embers, a painting on every back
  wall, a tall hall clock and sconces, a hall lamp). One look for every interactable: hovered = pale outline,
  selected = solid gold outline, a searched room = evidence marker that pops in when the search reply arrives,
  a running search = the room lamp pulses. Decorations are not pickable, so they never look like actions.
- **web/app/scene/engine.ts**: `lookToward()` eases the view a little toward the selected object (target and
  camera move together, 0.45 s; none with reduced motion). On narrow (portrait) canvases the vertical angle is
  widened so a phone sees the whole manor, capped at 80 degrees.
- **web/app/components/GameScene.client.vue**: shows a short HTML label inside the 3D box: what the mouse is
  over and what a click would do ("Wine Cellar: click to select, then Search"), else "Selected: <name>".
- **web/app/pages/games/mystery.vue**: notebook with room status (✓ searched / ○ not yet, text not only colour)
  and numbered clues; a transcript that keeps your place if you scroll up to re-read, with "Jump to the latest
  line"; an accusation review ("You will accuse X with Y") before sending; messages when the case is closed or
  a confirmation is waiting; a "Controls and help" panel.

## Checked in the real browser

- Hover shows the pale outline and the label; a click selects (gold outline, camera eases), 0 requests.
- Phone viewport 375 x 812: no horizontal overflow, whole manor visible, no button under 32 px tall, drawing
  buffer 513 x 631 for a 342 x 421 canvas (Medium cap).
- Keyboard only: "In the scene" Library button -> Enter selects -> Tab reaches "Search the Library".
- Screenshots: docs/screenshots/3d/mansion_stage20_hover.jpg, mansion_stage20_phone.jpg.

## Limits (honest)

- The art is simple low-poly boxes, cylinders and spheres: readable, not detailed. No textures or models.
- No sound: nothing in the game needs it, and shipping none keeps it free of licensing questions. The stored
  `sound` preference stays off.
- Clues cannot be grouped by room: the public view gives clue texts without their room, and the client does not
  guess. The notebook shows room status and the clues separately.
