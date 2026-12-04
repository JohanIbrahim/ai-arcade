# 3D performance (Prompt 25)

## Environment and method

- **Device:** the developer's Windows 11 laptop, GPU reported by WebGL as *ANGLE (Intel, Intel(R) Arc(TM) Graphics,
  Direct3D11)*: real hardware rendering, not software. Browser: the Chromium-based browser pane of the Claude
  desktop app, viewport emulated at 1440x900, device pixel ratio 1.5. Practice model (`start.py --practice`),
  production build (`nuxi build`, served by `.output/server`).
- **Hook:** open a game with `?gfx=bench` (same family as `?gfx=fail` / `?gfx=stall`). It exposes only renderer
  measurements as `window.__arcadeBench`: `measure()` (draw calls with and without the shadow pass, triangles,
  live geometries/textures/programs, drawing-buffer size, GPU name) and `bench(seconds, shadowPassEveryFrame)`,
  which renders every frame for the given time and returns median and p95 frame times. The game itself renders on
  demand, so this forced loop is the worst case (a continuous camera move or animation).
- **Sample:** 20 s per run, panel open (stage 1011x767 CSS px), default camera, quality Medium unless stated.

## Results

| Game | Draw calls (camera move) | Draw calls with shadow pass | Triangles | Buffer Low / Medium | 20 s sample, Medium, shadow pass every frame |
|---|---|---|---|---|---|
| Midnight Mansion | 64 (stage 25: 126) | 99 (stage 25: 223) | about 14,300 | 1011x767 / 1516x1150 | stage 27, 10 s: median 16.7 ms, p95 16.9 ms, 601 frames |
| Fridge Wars | 60 (stage 25: 70) | 90 (108) | about 16,000 | 1011x767 / 1516x1150 | stage 25: median 16.7 ms, p95 16.8 ms |
| Quiz Showdown | 61 (27) | 95 (48) | about 16,900 | 1011x767 / 1516x1150 | stage 25: median 16.7 ms, p95 16.8 ms |

Stage 27 (art direction) numbers come from `measure()` after the restyle; detail rose, draw calls stayed under
the ~150 budget because static props are merged (Decision 120).

Mansion, camera-only sample (no shadow pass): median 16.7 ms, p95 16.8 ms. All samples sit on the display's 60 Hz
refresh (vsync), so they show the target is met on this device but not how much headroom is left.

- **Quality caps** (`utils/graphics.ts`): Low 1x / Medium 1.5x / High 2x device pixels, plus a maximum buffer size
  (1280x800, 1920x1200, 2560x1600 pixels). On this 1.5x display High equals Medium. Low also turns off
  antialiasing and shadows (Mansion: 126 calls, 5,450 triangles).
- **Budget (about 150 calls, 150,000 triangles):** triangles are far below it everywhere. Draw calls are within it
  for every camera move; the Mansion's 223 only happens on frames where the scene content changes, and the
  sample shows those frames still at 60 FPS here.
- **Route entry/exit:** 10 lobby <-> Mansion round trips in the same tab: 1 canvas each time, 0 on the lobby,
  126 geometries / 3 textures / 3 programs every time, JS heap 47-51 MB (no growth trend). Counts stabilise.
- **Transfer:** three.js is two lazy chunks (380 KB + 191 KB raw; 76 KB brotli for the larger) loaded only on a
  game page; the lobby loads no renderer code (checked: 0 three.js requests on `/`). Scene modules are 13-19 KB
  raw each; no model, texture, font or sound files are downloaded. Lobby images: 18-25 KB JPEG each. Total built
  JS+CSS: about 266 KB gzipped. Files are cached by the browser after the first visit.

## Improvements made

1. **Shadow map only when the scene changes** (`scene/engine.ts`): the lights never move, so orbiting or zooming
   no longer redraws the shadow pass. Camera moves on Medium/High cost the Low-quality call count (Mansion 223 ->
   126 calls per frame) with the same picture (checked by screenshot before/after an orbit).
2. **Shadow casters trimmed** (`trimShadowCasters`): flat floors/rugs/papers and props under 0.3 units no longer
   cast (Mansion shadow pass 238 -> 223 calls).
3. **Pre-compressed static files** (`nuxt.config.ts`, `nitro.compressPublicAssets`): the Node server sends
   brotli/gzip copies (largest chunk 380 KB -> 76 KB on the wire). Applies to start.py, Docker and the Player
   bundle alike, since all three run `.output/server`.

Already in place from earlier stages: lazy scene loading, shared materials per colour, on-demand rendering, no
rendering while the tab is hidden, one ResizeObserver (no per-frame allocation), picking by raycast on click only.

## Not verified

- A modest device (integrated older GPU, phone): not available; no mobile FPS is claimed from a desktop viewport.
- Frame-time headroom above 60 Hz (vsync cap); Firefox/Safari.
- Docker and the Player bundle at run time with the network blocked: both copy `web/.output`, which holds the
  images and pre-compressed files (manifest/path inspected). In the local run, every request on the lobby and a
  game page went to `localhost` (0 external requests); the CSP also forbids other origins.
