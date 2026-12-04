#!/bin/sh
# Container entrypoint for gateway, mystery, kitchen and quiz.
# 1. Loads the generated secrets (/secrets/generated.env) for the names in SECRETS_WANTED,
#    but never overrides a value that came from the developer's own .env.
# 2. Builds DATABASE_URL for the gateway from the generated Postgres password.
# 3. Starts the service with uvicorn on ARCADE_BIND_HOST (0.0.0.0 inside the container, Decision 12).
set -eu

SECRETS_FILE="${SECRETS_FILE:-/secrets/generated.env}"
SECRETS_WANTED="${SECRETS_WANTED:-INTERNAL_SECRET}"

if [ "${1:-}" = "make-secrets" ]; then
  exec python /app/docker/make_secrets.py
fi

if [ -r "$SECRETS_FILE" ]; then
  while IFS='=' read -r key value; do
    case "$key" in
      ''|*[!A-Z0-9_]*) continue ;;
    esac
    case " $SECRETS_WANTED " in
      *" $key "*) ;;
      *) continue ;;
    esac
    eval "current=\${$key:-}"
    if [ -z "$current" ]; then
      export "$key=$value"
    fi
  done < "$SECRETS_FILE"
fi

if [ "${ARCADE_USES_POSTGRES:-0}" = "1" ] && [ -z "${DATABASE_URL:-}" ]; then
  : "${POSTGRES_PASSWORD:?no Postgres password: did secrets-init run?}"
  export DATABASE_URL="postgresql+psycopg://arcade:${POSTGRES_PASSWORD}@${POSTGRES_HOST:-postgres}:5432/${POSTGRES_DB:-arcade}"
fi
unset POSTGRES_PASSWORD

if [ "${1:-serve}" = "serve" ]; then
  exec python -m uvicorn main:app --no-proxy-headers --host "${ARCADE_BIND_HOST:-0.0.0.0}" --port "${PORT:?PORT is not set}"
fi
exec "$@"
