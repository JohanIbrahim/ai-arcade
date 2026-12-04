# Stage 3 notes: sessions (JWT) and rate limits

## gateway/security.py
- Makes the signed login note (JWT, HS256): `sub` (player ID as text), `iat`, `exp` (15 minutes), `jti` (token ID), `role`, `ver` (the player's token_version) and `sid` (session family). No email or key: anyone can read a JWT.
- `read_token` accepts only HS256 and requires exp, sub, jti and ver, so a token signed with `none`, another secret or a changed payload is a 401.
- Refresh tokens are random, stored only as SHA-256 hashes, and rotated on every use. If a used one comes back, that is theft: the whole family is revoked and the player's token_version goes up, which kills every access token they hold.
- `current_player` checks signature, expiry, the denylist (signed-out tokens), that the player still exists, and that `ver` matches. Every game route depends on it.
- Cookies are HttpOnly and SameSite=Lax; Secure is on whenever the request came over HTTPS (directly, or via a trusted proxy's x-forwarded-proto).

## gateway/limits.py
- Server-side rate limits as a sliding window: Redis (shared by every gateway worker) or an in-memory store for one process (tests and the Player build).
- Keys are SHA-256 hashes of "rule + who", so no email or IP is stored in Redis.
- `client_ip` believes X-Forwarded-For only when the connecting address is one of our own proxies (TRUSTED_PROXIES).
- A hit limit is a 429 with Retry-After and `{message, code: rate_limited, retry_after}`; the daily model budget (300 actions or 200,000 tokens per player per UTC day) answers `budget_exhausted`.
- Code owns who is signed in, who is over a limit and who has used their budget.

## gateway/main.py (Stage 3 changes)
- Login: limit check first, then the password, then the limit is cleared and the two cookies are set.
- Register is limited per IP, forgot per IP + email.
- New routes: `/auth/refresh`, `/auth/logout` (denylists the access token until it expires), `/auth/logout-all` (bumps token_version), `/api/me` (id, username, Game ID, role only).
- Change password, change username and delete account now use the session cookie plus the current password.
