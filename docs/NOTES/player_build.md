# Stage 15: the Player build

## ARCADE_MODE=player (shared/arcade.py, gateway/db.py, gateway/limits.py, gateway/main.py)
In player mode the gateway keeps accounts in gateway.db inside the player's data folder (ARCADE_DATA_DIR), and the
rate limits always count in memory (one process on one computer). Without an email in the settings,
`/auth/forgot` answers 503 `reset_disabled` and /health says `password_reset: false`, so the sign-in page shows
"Password reset is off" instead of promising a link that never comes. The developer build is unchanged.

## scripts/player_settings.py
What the first-run pop-up asks for: provider (OpenAI, Anthropic, Google, OpenRouter, Ollama, any OpenAI-compatible
server, or the practice model), the bare model name, the key, an optional base URL, and optional email settings.
It saves them only in the player's data folder (player_settings.json, owner-only) and turns them into the same
LLM_* / SMTP_* names the developer .env uses. "Test key" makes one 1-token request to the chosen provider.

## scripts/player_launcher.py
The small window a player opens. On first run it shows the settings pop-up, then starts the five processes on
127.0.0.1, opens the browser at http://localhost:3100, and stops everything when the window closes.
"Model settings" changes the model later (the games restart). Without a display it asks in the terminal.

## scripts/arcade_runner.py (Layout)
The same start code works from a developer checkout (one venv per service) and from an installed bundle
(bundle.json: one bundled Python, each service with its own _deps folder, a bundled node).

## scripts/build_player.py
Builds dist/ai-arcade-player-<os>-<arch>/ with the Python runtime, node, the code without tests, each service's
packages, the built pages and the launcher, then an archive. `--dry-run` prints the plan and checks the sources.
audit() fails the build if a .env, database, key, settings file, test folder or key-shaped string got in.

## .github/workflows/release-player.yml
On a version tag (v1.0.0) GitHub builds the Windows and Linux bundles on their own systems with a relocatable
Python 3.12 and attaches them to the release. It runs only when you push a tag yourself.

## tests/system/test_player_mode.py
Player gateway: SQLite in the data folder, memory limits (even when Redis is configured), reset off without email
and on with it. Settings round-trip for every provider into all three frameworks' model strings. Test Key messages,
the bundle layout, the dry run and the audit.

## First full build (2026-12-04)
- scripts/service_boot.py: starts one bundled service. It adds the service's `_deps` folder as a site folder (so `.pth` files such as pywin32's are read) and then runs uvicorn. Why: the kitchen crashed in the bundle without it. Code owns: nothing about the game, only how the process starts.
- build_player.copy_web_output(): copies the built web pages *with* their `node_modules`, which the Nuxt server needs at run time. Why: the first build left them out and the web page could not start.
- build_player.audit(): now accepts public certificates and `.env.example` templates that come inside third-party packages, but still fails on a private key anywhere or on our own `.env`/database/key files.
- Packages are installed with the Python that runs the build, because the copied runtime has no pip.
- Result: a 1.5 GB folder (Python 143 MB, apps and packages 1.4 GB) zipped for download; checked end to end on spare ports (four services, web, register, sign-in, a quiz, the leaderboard).
