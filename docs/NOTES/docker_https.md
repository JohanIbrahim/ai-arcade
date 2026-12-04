# Stage 13: HTTPS, Docker Compose and generated secrets

## Caddyfile
Caddy (2.11.9, pinned) is the HTTPS front door for https://arcade.localhost. It only uses `reverse_proxy` to the web
app, makes its own local certificate (`tls internal`, no public CA), redirects plain HTTP to HTTPS, and adds HSTS,
nosniff and X-Frame-Options DENY. The same file works natively (upstream 127.0.0.1:3100) and in Docker (web:3100).

## docker/make_secrets.py
Runs once in the `secrets-init` container. It writes random 64-hex-character JWT_SECRET, INTERNAL_SECRET and
POSTGRES_PASSWORD into the `secrets` volume, and keeps them on later runs so nobody is logged out by a restart.
This is why `docker compose up` works on a fresh clone with no .env (Decision 15). It never prints a value.

## docker/entrypoint.sh
Starts each Python service. It loads only the secrets that service needs (SECRETS_WANTED: games get just the
internal secret), never overrides a value from the developer's .env, builds the gateway's Postgres DATABASE_URL,
and runs uvicorn on 0.0.0.0 inside the container (Decision 12). The password itself is unset before the app starts.

## Dockerfile and web/Dockerfile
One Python 3.12 recipe for gateway, mystery, kitchen and quiz (`--build-arg SERVICE=...`), keeping the repo layout so
imports work as in development. The web image builds Nuxt in one stage and runs only `.output` in the next.
Both run as a non-root user. `.dockerignore` keeps .env, keys, databases, virtualenvs and node_modules out of images.

## docker-compose.yml
The whole system with one command: secrets-init, postgres 16, redis 7, mailpit, gateway, three games, web and caddy.
Every published port is on 127.0.0.1 only; containers drop all Linux capabilities and cannot gain new privileges.
Caddy and web have fixed addresses so each next hop trusts X-Forwarded-For only from the one proxy in front of it.
The practice model is the default; a .env may set only the model, price and mail settings listed in the file.

## arcade.json
The machine-readable map for the instructor's checker (brief 10.1): page address, sign-up/sign-in fields, and the
new/get/action/leaderboard paths of each game. tests/system/test_arcade_json.py checks it against web/server/api.

## tests/system/test_response_scanner.py
Plays every game as four players, triggers error paths (bad JSON, wrong passwords, forged tokens, forbidden paths,
another player's game, a game that is down) and scans every response body and header for password hashes, token
hashes, service secrets, the model key, the mystery solution, the quiz answer key, other players' emails, echoed
passwords and stack traces. tests/system/test_docker_files.py checks the compose rules without needing Docker.
