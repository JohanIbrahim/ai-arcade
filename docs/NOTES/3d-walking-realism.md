# Stage 29: walking, realism, no fullscreen

- scene/walker.ts: moves the player's character. W/A/S/D are read relative to the camera, diagonals are not faster, and a slow frame can move at most 50 ms worth. The character is a circle that cannot enter wall/furniture boxes or people circles; it slides along them. It also swings legs and arms and makes the camera follow. It never sends a request.
- GameScene.client.vue: listens for W/A/S/D and E on the window, but ignores keys typed into fields, pauses when the page says so (dialogs, fridge close-up), and stops on blur or a hidden tab. E sends the same "pick" as a click, so the page's existing guarded actions decide what happens.
- scene/textures.ts: draws wood, stone, wallpaper, tiles, marble and steel patterns on canvases at runtime and gives them real-size UVs; adds soft reflections. Nothing is downloaded.
- mystery.ts / kitchen.ts: build the detective and the head chef with hip and shoulder pivots, collect collision boxes from the finished furniture before merging it, and hand both to a Walker.
- Fullscreen was removed (button, composable, saved setting); the stage is simply large inside the page.
