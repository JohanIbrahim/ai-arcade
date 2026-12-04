# Stage 12: the Nuxt 4 web app (web/)

## nuxt.config.ts
Turns server rendering off (every page is behind sign-in), sets the dev port 3100, and reads the gateway address
from `NUXT_GATEWAY_URL`. It adds security headers to every page (CSP, no framing, nosniff) and `no-store` on `/api/**`.
`NUXT_TRUSTED_PROXIES` lists our own proxy (Caddy) whose x-forwarded-for header may be kept.

## server/utils/gateway.ts
The one function that talks to the gateway: `forward()`. It sends the cookie up, passes every Set-Cookie,
status code, Retry-After and request id back, and streams server-sent events straight through.
It drops a browser-sent x-forwarded-for unless the peer is a trusted proxy, so nobody can dodge the rate limits.
If the gateway is down it answers 503 `gateway_unavailable` in the usual `{message, code}` shape.

## server/api/** (health, me, auth, leaderboard, games)
Thin routes that each forward one kind of call. Auth actions are an allow-list by name; game paths must be
GET/POST, a known game and a safe path (no `..`, no `internal`). The gateway checks again; this is the first fence.
The browser never learns the gateway's or the games' addresses.

## app/composables (useApi, useAuth, useLeaderboard, useMystery, useKitchen, useQuiz)
`useApi` is the fetch wrapper: on 401 it tries one cookie refresh, then sends the player to /login; on 429 it
shows a banner with the wait time. The game composables hold page state and keep only the current game id in
localStorage so a refresh resumes the game. The mystery one reads the SSE stream token by token.

## app/pages and components
login (sign in, register, forgot, reset), reset (reads the token from the `#fragment` and clears it),
index (game cards, health badge, top scores), account (change name or password, sign out everywhere, delete),
one page per game and a full leaderboard page. Pages only display what the server decides: scores, verdicts,
allergy refusals and timers all come from the game services.

## app/middleware/auth.global.ts
Sends signed-out visitors to /login (except /login and /reset). It is a convenience only: the real check is the
gateway refusing calls without a valid cookie (tested in tests/system/test_web_proxy.py).

## tests/system/test_web_proxy.py
Starts the three games, the gateway and the built web server (`node .output/server/index.mjs`) and checks:
headers, HttpOnly cookies passing through, refused paths, a streamed mystery turn, a kitchen order and a quiz
reaching the leaderboards, the 429 with Retry-After, and that a spoofed x-forwarded-for does not dodge the limit.
Needs `npm run build` in web/ first (skipped otherwise).
