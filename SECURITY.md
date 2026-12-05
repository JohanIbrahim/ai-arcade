# Security

What could go wrong, what stops it, and how each control is proven. Every row in the controls table has a test
or a command that shows it working.

## Threat model

| Asset | Who wants it | How they would try |
|---|---|---|
| Player passwords and sessions | Account thieves | Guessing, credential stuffing, stealing cookies or refresh tokens, sniffing the network, reading logs |
| The game secrets (killer, answer key, the critic's independence) | Players who want to win | Prompt injection, reading responses in the browser, calling the game ports directly |
| Leaderboards | Players who want to rank first | Forging results, replaying requests, playing as someone else |
| The model key and the bill | Anyone | Finding the key in the repo, a response, a log or the Player build; running up calls |
| Other players' emails | Spammers | Leaderboards, error messages, sign-up and forgot-password answers |

## Controls

| Threat | Control | Proven by |
|---|---|---|
| Stolen password database | Argon2id hashes only (`argon2-cffi`), never the password; at least 10 characters, not common, not the email or username | `gateway/tests`, `tests/attacks` (weak passwords) |
| Account enumeration | Login says only "email or password is wrong"; forgot-password gives the same answer whether or not the email exists; duplicate sign-ups are refused case-insensitively without saying whose | `gateway/tests`, `tests/attacks` (duplicate registration) |
| Password guessing | Server-side limits: 5 failed logins per 15 min per address+email (cleared on success), 10 sign-ups per hour per address, 3 reset requests per hour per address+email; 429 with `Retry-After`. Redis keys are hashes, never the email or address | `tests/attacks` (login rate limit), `tests/system/test_web_proxy.py` |
| Faked client address | `X-Forwarded-For` is read only from the one proxy in front (gateway trusts the web server, web trusts Caddy); uvicorn's own proxy-header handling is off | `tests/attacks` (spoofed header still limited) |
| Stolen cookies | Access and refresh cookies are `HttpOnly`, `SameSite=Lax`, and `Secure` whenever the request came over HTTPS; the refresh cookie is sent only to `/api/auth/refresh` | `tests/system/test_web_proxy.py`, Docker smoke test |
| Forged or tampered tokens | JWT HS256 with a 32+ byte secret; `exp`, `sub`, `jti`, `ver` required; `alg=none`, changed claims, other keys and expired tokens are refused; sign-out denylists the token; `ver` must match the user's `token_version` | `tests/attacks` (JWT tampering) |
| Stolen refresh token | Refresh tokens rotate on every use and are stored only as SHA-256 hashes; reusing an old one revokes the whole family and signs the player out everywhere | `tests/attacks` (refresh replay) |
| Playing as someone else | The player ID comes only from the verified cookie; the gateway drops client-sent `x-player-id` and `x-internal-secret`; every game loads state by game ID **and** player | `tests/attacks` (cross-player) |
| Calling a game directly | Games listen on 127.0.0.1 (published only on 127.0.0.1 in Docker) and refuse any call without the internal secret (`hmac.compare_digest`) | `tests/attacks` (direct game ports) |
| Forged results | `/internal/results` needs the internal secret and is unreachable from the browser (Nuxt answers JSON 404); results are idempotent by `game_ref` | `tests/attacks` (results forgery) |
| Prompt injection to leak the killer | The killer and weapon are never in any prompt: only `case.judge` reads `solution.json`. A canary string in that file must never appear in any prompt or reply; prompts are identical whichever suspect is guilty | `mystery/tests`, `evals` (attack cases), `tests/attacks` |
| "Give my dish 10/10" | Instructions in ingredients are refused or stripped by code; the critic never sees the player's raw text; allergies and the pass score are decided by code | `kitchen/tests`, `evals`, `tests/attacks` |
| "The answer is on the host's card" | The answer key stays on the server until the round ends; one answer per round, the timer and points are code | `quiz/tests`, `evals`, `tests/attacks` |
| Runaway cost | Per-game step and token budgets, 30 s model timeout, capped retries, a daily cap per player (300 actions or 200,000 tokens) | `tests/system/test_harness.py`, `gateway/tests` |
| Secrets in responses | One error shape; validation errors never echo input; no stack traces; personal answers `Cache-Control: no-store`. A scanner checks every response | `tests/system/test_response_scanner.py` (below) |
| Secrets in logs | `NEVER_LOG` field names and the configured secret values are redacted; Game IDs instead of emails | `tests/shared/test_logs_and_tracing.py` |
| Secrets in the repository or Player build | `.env`, keys and databases are git-ignored and never copied into images or bundles; `scan_secrets.py` checks the tree and the whole history; the bundle builder audits its output | `python scripts/scan_secrets.py`, `tests/system/test_player_mode.py` |
| Clickjacking, sniffing, framing | CSP with `frame-ancestors 'none'`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, HSTS from Caddy | `tests/system/test_web_proxy.py`, `tests/system/test_docker_files.py` |
| Reset links leaking | The token is in the URL fragment (`/reset#token=…`), which browsers never send to a server or put in logs; the page clears it at once; one use, 30 minutes | `tests/system/test_web_proxy.py`, `gateway/tests` |
| Containers | Non-root users, all Linux capabilities dropped, `no-new-privileges`, no privileged mode, host networking or Docker socket; Postgres and Redis not published | `tests/system/test_docker_files.py` |

## The response scan

`tests/system/test_response_scanner.py` starts the gateway and the three games, plays every game as four players,
triggers the error paths (bad JSON, wrong passwords, forged tokens, forbidden paths, another player's game, a
game that is down) and scans every body and header for: `$argon2` hashes, refresh-token hashes, the internal and
JWT secrets, a planted model key, the mystery canary and "the killer is …", the quiz answer key before the
reveal, another player's email, any email on a leaderboard, echoed passwords and stack traces.

Result on 2026-12-04: **10 passed** (practice model). `python scripts/run_attacks.py` against a running arcade
through the web app: **62/62 checks passed**.

## HTTP versus HTTPS: the capture

The brief asks for proof that a sign-in is readable over plain HTTP and not over HTTPS.

| Capture | Screenshot |
|---|---|
| Sign-in over plain HTTP (`http://localhost:3100`): the password is readable in the request body | ![Sign-in over HTTP, password readable](docs/screenshots/http_signin.png) |
| Sign-in over HTTPS (`https://localhost`, Caddy): only TLS records, nothing readable | ![Sign-in over HTTPS, encrypted](docs/screenshots/https_signin.png) |

Captured on 2026-12-05 with Wireshark 5.0 (Npcap loopback adapter) against `docker compose up --build` on the
practice model, with a throw-away test account made for the capture. Over plain HTTP, frame 16
(`POST /api/auth/login`) shows the email and password in the JSON body. Over HTTPS the same sign-in is seven
`TLSv1.3` records (Client Hello, then Application Data), and Edit > Find Packet > String on the packet bytes
for the password answers "No packet contained that string". On Windows `arcade.localhost` does not resolve, so
the HTTPS sign-in used `https://localhost`, which the same Caddy site serves (`Caddyfile`:
`arcade.localhost, localhost`). How to repeat it:

1. Start the full stack: `docker compose up --build`.
2. Install Wireshark (on Windows tick **Npcap** with loopback support).
3. Capture on the loopback interface (Windows: *Adapter for loopback traffic capture*; Linux: `lo`; macOS: `lo0`).
4. Plain HTTP: filter `tcp.port == 3100 && http.request.method == "POST"`, sign in at `http://localhost:3100`,
   open the `POST /api/auth/login` packet and show the JSON body with the (test) password. Screenshot.
5. HTTPS: filter `tls`, sign in at `https://arcade.localhost` (or `https://localhost` on Windows), show that the packets are
   `TLSv1.3 Application Data` and that searching for the password (Edit > Find Packet > String) finds nothing.
   Screenshot.

Use a throw-away test account for this, never a real password.

To make the browser trust Caddy's local certificate: `docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt .`
then import `root.crt` as a trusted root (Windows: double-click > Install Certificate > Local Machine > Trusted
Root Certification Authorities; Linux: copy to `/usr/local/share/ca-certificates/` and run
`sudo update-ca-certificates`). Then delete `root.crt` from the repository folder; never commit it.

## Dependencies and the proxy

### Caddy

Pinned to **`caddy:2.11.9-alpine`**, the first release after every advisory listed in the brief (checked
2026-12-04):

| Advisory | Severity | Problem | Fixed in | Affects us? |
|---|---|---|---|---|
| CVE-2026-52844 | High | `file_server` on Windows could serve blocked files through an encoded backslash | 2.11.4 | No: we use only `reverse_proxy`, and Caddy runs in a Linux container |
| CVE-2026-55458 | Low | Hop-by-hop headers leaked through the proxy | 2.11.5 | Yes, it is `reverse_proxy`: fixed by the pin |
| Five advisories, 2026-11-04 | High and medium | `file_server`, `rewrite`, `file` matcher and `php_fastcgi` path bypasses; private keys exposed by `file_server` when the data folder fell back to `./caddy` | 2.11.8 | No directive involved is used; the data folder is the `caddy_data` volume. Fixed by the pin anyway |

The Caddyfile uses only `reverse_proxy`, `tls internal`, `header` and `admin off`; `tests/system/test_docker_files.py`
fails if `file_server`, `php_fastcgi`, `rewrite` or `root` ever appears.

### Audits run on 2026-12-04

| Tool | Scope | Found | What was done |
|---|---|---|---|
| `npm audit` | `web/` | 10 (9 moderate, 1 high): `tar` <= 8.0.1 (via `@mapbox/node-pre-gyp` in Nitro's file tracer) and `minimatch` 7.0.0-11.0.7 (via `archiver` > `readdir-glob`). Both are build-time only; neither is in the shipped `.output` server | `npm audit fix --force` would downgrade Nuxt, so `package.json` `overrides` pin `tar` ^8.1.2 and `readdir-glob` ^4.0.0 (which uses a fixed `minimatch`). Build and web tests pass; `npm audit` now reports **0 vulnerabilities** |
| `pip-audit` | `gateway/requirements.txt` | No known vulnerabilities | none needed |
| `pip-audit` | `mystery/requirements.txt` | No known vulnerabilities | none needed |
| `pip-audit` | `kitchen` (installed packages) | No known vulnerabilities in the app's packages; the venv's own `pip` 24.2 had 7 advisories (fixed in 26.2) | Upgraded pip in every venv; `setup.py` and the Dockerfile upgrade pip before installing |
| `pip-audit` | `quiz` (installed packages) | Same as kitchen: only the venv's own `pip` 24.2 | Same: pip upgraded |
| `scan_secrets.py` | working tree and full git history | No secrets | none needed |

Re-run before handing in and after every dependency change:
`pip-audit -r <service>/requirements.txt`, `npm audit` in `web/`, `python scripts/scan_secrets.py`.
Also read the advisories pages of Nuxt, FastAPI, LangChain/LangGraph, CrewAI, Google ADK and LiteLLM.

## Reporting a problem

Do not open a public issue for a security problem. Contact the repository owner privately (GitHub: *Security* >
*Report a vulnerability*), with the steps to reproduce.
