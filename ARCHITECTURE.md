# Architecture

## The picture

```mermaid
flowchart LR
    B[Browser] -- HTTPS --> C[Caddy 2.11.9<br/>reverse_proxy only]
    B -. "http://localhost:3100<br/>(this computer only)" .-> W
    C --> W["Nuxt 4 web app :3100<br/>pages + server/api (the only door)"]
    W -- "cookie, x-forwarded-for,<br/>x-request-id" --> G["FastAPI gateway :8300<br/>accounts, JWT, limits, proxy,<br/>results, leaderboards"]
    G --> DB[("PostgreSQL (Docker)<br/>or SQLite: users, tokens, results")]
    G --> R[("Redis (Docker)<br/>or memory: rate limits, spend caps")]
    G -- "x-internal-secret, x-player-id,<br/>x-request-id" --> M["mystery :8301<br/>LangChain + LangGraph"]
    G --> K["kitchen :8302<br/>CrewAI"]
    G --> Q["quiz :8303<br/>Google ADK"]
    M & K & Q -- "POST /internal/results<br/>(internal secret)" --> G
    M & K & Q --> H["harness/guard.py<br/>clean, validate, budget, timeout"]
    H --> L["model adapters (llm.py)<br/>any provider via LLM_PROVIDER/LLM_MODEL<br/>or the practice model"]
    M & K & Q --> S[("SQLite game state<br/>+ LangGraph checkpoints")]
```

The same in words: **browser → (Caddy) → Nuxt → gateway → one game → harness → model adapter**, and back.
The browser only ever talks to Nuxt. Only the gateway talks to the games. Only code (never the model) decides
outcomes; the games push finished results to the gateway, which owns the leaderboards.

| Part | Owns | Never does |
|---|---|---|
| Nuxt server (`web/server/api`) | Which paths exist for the browser; passing cookies, status codes and Retry-After through | Reading tokens, deciding access, talking to a game directly |
| Gateway | Sign-in, cookies, JWT checks, rate limits, daily spend caps, the allow-list of game paths, results, leaderboards | Calling a model |
| Game service | Game state and rules; the only reader of its secret (killer, answer key) | Trusting anything not sent by the gateway with the internal secret |
| Harness (`harness/guard.py`) | Input cleaning, output validation, step and token budgets, timeouts, fallbacks | Making game decisions |
| Model adapter (`llm.py`) | Turning `LLM_PROVIDER` + `LLM_MODEL` into the framework's model; the practice model | Seeing secrets |

### The 3D pages

The 3D scenes add no new path to the server. On a game page:

```
3D scene (canvas, three.js)  --pick: "suspect s2", "pad 1", "tomato"-->  page (GameShell + in-world surfaces)
HTML buttons, forms, keys    --------------------------------------->  page
page  --one command-->  game controller (useMystery / useKitchen / useQuiz, one request gate per game)
controller  --existing /api/... call-->  Nuxt server routes  -->  gateway  -->  game service
```

All game text is drawn on canvas surfaces inside the scene (`web/app/scene/surface.ts`, Decision 129): the Mansion
notebook and evidence board, the kitchen chalkboard and star board, the quiz studio and podium screens. What a
surface says is a pure function of the public game view (`web/app/utils/*Boards.ts`), so it can never show a secret;
typing uses real HTML inputs placed over the inspected surface.

In the Mansion and the kitchen the player can also walk (W A S D, `web/app/scene/walker.ts`). Walking only moves
the character in the picture and sends nothing; pressing **E** near something emits the same pick as a click.

The scene only shows public state and reports what the player picked; it never calls the API. Each game has one
controller and one gate (one command at a time, no automatic resend; an uncertain reply is followed by a GET), kept
outside the canvas, so a graphics failure, Retry 3D, a quality change or a resize never repeats or loses a
command, and the quiz countdown comes only from the server's reply.

## One click, step by step

Example: the player asks a suspect a question in Midnight Mansion.

1. **Browser → Nuxt.** The page calls `POST /api/games/mystery/games/{id}/ask/stream` with
   `{"suspect": "s2", "question": "..."}`. The `access_token` cookie (HttpOnly, SameSite=Lax, Secure over HTTPS)
   goes with it automatically; page code cannot read it. Over HTTPS Caddy is in front and adds
   `X-Forwarded-For` and `X-Forwarded-Proto: https`.
2. **Nuxt checks the path.** `server/api/games/[game]/[...path].ts` accepts only GET/POST, a known game and a safe
   path, refuses bodies over 16 KB, and forwards to the gateway's `/games/mystery/games/{id}/ask/stream`. It keeps
   a client-sent `X-Forwarded-For` only if the peer is Caddy (`NUXT_TRUSTED_PROXIES`), then appends the peer.
   It passes the cookie and an `x-request-id` if the browser sent a valid one.
3. **Gateway: who is this?** The request-context middleware gives the click a request ID (`req_` + 12 hex) or keeps
   the valid one it got, and logs one line per request. `current_user` reads the `access_token` cookie and checks
   the JWT: HS256 with `JWT_SECRET`, required `exp`, `sub`, `jti`, `ver`; the `jti` must not be on the sign-out
   denylist and `ver` must equal the user's `token_version` (bumped by "sign out everywhere", password change and
   refresh-token theft). Any failure: 401 `unauthorized`.
4. **Gateway: is it allowed now?** The path must be in `ALLOWED_PATHS["mystery"]` with its method, else 404.
   Rate limits run before anything is forwarded: actions 30 per minute per player, new games 10 per hour per
   player, and the daily spend cap (300 model actions or 200,000 tokens per player per day). The client address
   comes from `X-Forwarded-For` only when the direct peer is in `TRUSTED_PROXIES` (the web server).
5. **Gateway → game.** The proxy drops any client-sent `x-internal-secret` and `x-player-id`, then adds the real
   ones: `x-internal-secret: INTERNAL_SECRET`, `x-player-id: TQ-…` (the Game ID, never the email) and
   `x-request-id`. Timeout 60 s. Server-sent events are streamed through (`forward_stream`).
6. **Game: check and play.** `from_gateway` compares the secret with `hmac.compare_digest` (403 otherwise) and the
   game loads the state for that game ID **and** that player (another player's game is a 404). The harness cleans
   the question (control characters, 200 characters), checks the step and token budget, and the LangGraph turn
   calls the model through the adapter with a timeout. The suspect's prompt holds only that suspect's public card,
   the room, recent lines and the question, marked as in-world dialogue; it never holds the solution.
7. **Back.** Tokens stream to the page as `data: {"type": "token"}` events, then a final `done` event with the new
   public game state. Every model call is recorded (tokens, latency, cost, outcome) and logged with the same
   request ID; personal answers carry `Cache-Control: no-store`.
8. **When a game ends**, the game pushes `POST {GATEWAY_URL}/internal/results` with the internal secret
   (`game`, `player_id`, `game_ref`, `outcome`, `points`, `effort`). It is idempotent by `game_ref`; if the push
   fails it is retried on the next read of that game. The gateway's leaderboard cache (30 s) is cleared.
   `/internal/results` is not reachable from the browser: Nuxt has no route for it (JSON 404) and the gateway
   requires the secret.

### When something goes wrong

| What happens | Where it is caught | What the player sees |
|---|---|---|
| Too many requests (login failures, actions, new games) | Gateway limiter, before forwarding | 429 `rate_limited` with `Retry-After`; the page shows a banner with the wait |
| Daily model budget used | Gateway spend cap | 429 `budget_exhausted`: "You have used today's model budget. Come back tomorrow." |
| Access token expired | Gateway JWT check (401) | The page calls `POST /api/auth/refresh` once (rotating refresh token) and repeats the request; if that fails, back to sign-in |
| Refresh token used twice (stolen) | Gateway refresh rotation | The whole token family is revoked and `token_version` bumped: every session of that player is signed out |
| Invalid input (too long, wrong suspect, bad ingredients) | Gateway body size, game validation, harness | 400/422 with `{message, code}`; the input is never echoed back; game state unchanged |
| Per-game budget reached (steps or tokens) | Harness `require_budget` | 409 `budget_exceeded`: finish the game without the AI or start a new one |
| Model slow or failing | Harness timeout (30 s) and fallbacks | Mystery: a neutral line ("…mutters something you cannot make out"), turn kept; kitchen: job `failed`, nothing served; quiz: the round is retried or skipped, scores intact |
| Game service down | Gateway proxy (connect error) | 503 `game_unavailable`: "This game is not running right now"; the other games and sign-in keep working |
| Game takes over 60 s | Gateway proxy timeout | 504 `game_timeout` |
| Unexpected error in a game | Game error handler, gateway | 502 `game_error` with a generic message; the stack trace stays in the logs |
| Gateway down | Nuxt | 503 `gateway_unavailable` |

Every error has the same shape: `{"message": "...", "code": "...", "retry_after": n (only for 429)}`.

## Endpoints

### Nuxt server (what the browser can call)

| Method and path | Goes to |
|---|---|
| `GET /api/health` | gateway `/health` (status, games up, model provider, password reset on/off) |
| `GET /api/me` | gateway `/me` |
| `POST /api/auth/{register, login, logout, logout-all, refresh, forgot, reset, change-password, change-username}` | gateway `/auth/<same>` (refresh: `/api/auth/refresh`, the refresh cookie's path) |
| `DELETE /api/auth/account` | gateway `DELETE /auth/account` |
| `GET /api/leaderboard/{mystery, kitchen, quiz}` | gateway `/leaderboard/<game>` |
| `GET, POST /api/games/{mystery, kitchen, quiz}/{path}` | gateway `/games/<game>/<path>` (streams `.../stream`) |
| anything else under `/api/` | JSON 404 |
| every other path | the Nuxt pages (single-page app; signed-out visitors are sent to `/login`) |

### Gateway

| Method and path | Who may call | What it does |
|---|---|---|
| `GET /health`, `/api/health` | anyone | Database, limiter, each game's health, model provider, password reset |
| `POST /auth/register` | anyone (10 per hour per address) | Create an account; Argon2id hash; returns username and Game ID |
| `POST /auth/login` | anyone (5 failures per 15 min per address and email) | Sets the access and refresh cookies |
| `POST /auth/refresh`, `/api/auth/refresh` | refresh cookie | Rotates the refresh token; reuse = theft |
| `POST /auth/logout`, `/auth/logout-all` | signed in | Revoke this session (denylist the access token) or all sessions |
| `POST /auth/forgot` | anyone (3 per hour per address and email) | Mails a one-time link `/reset#token=…` (30 min); same answer whether or not the email exists |
| `POST /auth/reset` | anyone with a reset token | New password; all sessions end |
| `POST /auth/change-password`, `/auth/change-username` | signed in | Change them (password needs the current one) |
| `DELETE /auth/account` | signed in | Delete the account, its results, and its data in every game |
| `GET /me`, `/api/me` | signed in | Username and Game ID |
| `GET /leaderboard/{game}`, `/api/leaderboard/{game}` | signed in (30 per minute) | Top 10 and your own row; ranking rule in the README |
| `GET, POST /games/{game}/{path}`, `/api/games/...` | signed in | Allow-listed proxy to the game (below) |
| `POST /internal/results` | games only (internal secret) | Record a finished game (idempotent) |

### Game services (only the gateway, with `x-internal-secret` and `x-player-id`)

| Game | Endpoints |
|---|---|
| mystery | `POST /games` (new case), `GET /games/{id}`, `POST /games/{id}/ask`, `POST /games/{id}/ask/stream` (SSE), `POST /games/{id}/search`, `POST /games/{id}/files`, `POST /games/{id}/accuse`, `POST /games/{id}/confirm` |
| kitchen | `POST /orders` (202, background job), `GET /orders/{id}` |
| quiz | `POST /games`, `GET /games/{id}`, `POST /games/{id}/next`, `POST /games/{id}/answer`, `POST /games/{id}/finish` |
| every game | `GET /health` (anyone); internal secret only: `GET`/`DELETE /internal/calls` (recorded model calls, for report.py), `DELETE /internal/players/{player_id}` (account deletion); practice model only: `GET`/`DELETE /internal/prompts`, `POST /internal/fake` (for tests and evals; 404 with a real model) |

## Where data lives

| Data | Developer build (Docker) | Developer build (scripts/start.py) | Player build |
|---|---|---|---|
| Accounts, refresh tokens, results | PostgreSQL 16 | SQLite `data_runtime/gateway.db` | SQLite in the player's data folder |
| Rate-limit and spend counters | Redis 7 | memory (or Redis if `REDIS_URL` is set) | memory |
| Game state, LangGraph checkpoints | SQLite in each game's volume | SQLite in `data_runtime/` | SQLite in the player's data folder |
| Secrets (JWT, internal) | generated into the `secrets` volume | `.env` or `data_runtime/dev_secrets.env` | generated into the player's data folder |
| Model key | `.env` | `.env` | `player_settings.json` (0600) in the data folder |
| Logs | stdout + `/data/logs/*.jsonl` | `data_runtime/logs/` | `logs/` in the data folder |
