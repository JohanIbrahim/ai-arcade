# Stage 7: gateway proxy, results and leaderboards

## gateway/proxy.py
- Forwards a signed-in player's request to one game service, only if the method + path is in ALLOWED_PATHS (anything else is 404).
- Builds the internal headers itself (internal secret, x-player-id from the cookie's user), so whatever the browser sent in those headers is thrown away.
- Turns game failures into the one error shape: 503 not running, 504 too slow, 502 broken; no stack traces or internal addresses reach the player.
- forward_stream passes server-sent events through for the mystery interrogation; ping and purge_player serve /health and account deletion.

## gateway/results.py
- The Result table: one row per finished game, unique by (game, game_ref), deleted with the user (ON DELETE CASCADE).
- record_result validates game, outcome and player, and is idempotent so a game can safely retry its push.
- ranking_rows applies the three ranking rules in plain Python; board() returns the top 10 plus the caller's own rank, with username and game_id only.

## gateway/main.py (stage 7 additions)
- /health and /api/health check the database, the limiter and each game without exposing where they run.
- /internal/results is secret-only; /leaderboard/{game} needs sign-in and is rate limited.
- /games/{game}/{path} and /api/games/... check sign-in first, then the allow-list, then limits (new game, action, daily budget), then forward.

## gateway/tests/test_proxy_and_leaderboards.py
- A mock transport plays the three games, so tests prove: signed-out calls never reach a game, spoofed headers are replaced, unlisted paths 404, one game down leaves the rest working, and results/boards behave (idempotent, separate, private, cascade on delete).
