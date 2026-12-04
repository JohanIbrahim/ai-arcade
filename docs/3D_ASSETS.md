# 3D assets: what ships and where it comes from

| Asset | Where | Provenance / licence |
|---|---|---|
| All scene geometry (manor, kitchen, studio, figures, props) | `web/app/scene/*.ts` | Original procedural code written for this project (three.js boxes, cylinders, cones); no downloaded models |
| Labels on the kitchen items and the quiz screen | `CanvasTexture` drawn at run time in `scene/kitchen.ts`, `scene/quiz.ts` | Generated in the browser from public game text; system font, no font file |
| Lobby scene captures | `web/public/images/{mystery,kitchen,quiz}.jpg` (18-25 KB) | Screenshots of this project's own scenes, taken in the built-in browser |
| Renderer | `three` npm package (MIT), bundled into `.output/public/_nuxt` | Installed by npm; no CDN |
| Fonts | none shipped | System font stacks only |
| Sound | none | The games have no audio |
| Decoders (Draco, KTX2, Basis) | none needed | No compressed models or textures are used |

Rules kept: everything is served by the app itself (`start.py`, Docker, Player), no runtime CDN, remote font,
model or decoder URL; the CSP (`default-src 'self'`) would block them anyway. No asset carries private game data:
the captures show only the public scene.
