# Stage 28: playing inside the scene

- GameShell.vue: the frame around every game. Slim toolbar (Help, sound, settings, Reset camera, round fullscreen button) above the stage; dialogs live inside the frame, so fullscreen takes the whole game. It owns no game actions.
- GameScene.client.vue: loads the 3D scene, turns clicks into picks, gives each pickable a hidden focusable button for keyboard players, and offers `at(kind, id)` so pages can pin cards and speech bubbles to things in the scene. Camera flights (`flyTo`, `flyHome`) stop as soon as the player drags.
- scene/engine.ts: adds projection helpers, camera flights and `stopAnimation`. It still never sends requests.
- useArcadeAudio.ts: short sounds made by Web Audio at runtime (no files). Mute and volume come from saved settings; nothing plays before the first click or key.
- utils/fx.ts: `firstTime(key)` remembers which outcome effects already played in this tab, so reloads and remounts stay quiet.
- pages/games/*.vue: each page maps picks to the existing controller actions (ask, search, files, accuse/confirm; submit order; start/next/answer/reveal). The server still decides guilt, allergies, scores and timers.
