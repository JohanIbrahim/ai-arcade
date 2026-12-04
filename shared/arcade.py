import hmac
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Header, HTTPException

ROOT = Path(__file__).resolve().parents[1]
# The developer's .env fills settings that are not already set. Never in player mode (a player's settings come
# from the launcher, and a developer .env in the same checkout must not leak into it), and never when
# ARCADE_NO_DOTENV=1 (the test harnesses: a test must not inherit the developer's database, Redis, mail or model).
if os.environ.get("ARCADE_MODE", "").strip().lower() != "player" and os.environ.get("ARCADE_NO_DOTENV") != "1":
    load_dotenv(ROOT / ".env")

DEFAULTS = {"LLM_PROVIDER": "fake", "LLM_MODEL": "fake", "LLM_API_KEY": "", "LLM_BASE_URL": ""}

RESULT_TRIES = 3
RESULT_TIMEOUT_SECONDS = 5


def setting(name, default=None):
    value = os.environ.get(name, "").strip()
    if value:
        return value
    if default is None:
        raise RuntimeError(f"{name} is not set. Add it to .env")
    return default


def llm_settings():
    return {name: setting(name, default) for name, default in DEFAULTS.items()}


def is_fake():
    return llm_settings()["LLM_PROVIDER"].lower() == "fake"


def arcade_mode():
    """developer (default) or player (the installed Player build)."""
    return setting("ARCADE_MODE", "developer").lower()


def is_player():
    return arcade_mode() == "player"


def password_reset_on():
    """Reset mail works in the developer build (Mailpit) and in the Player build only once the player added email."""
    return not is_player() or bool(setting("SMTP_HOST", ""))


def secret_matches(given):
    expected = setting("INTERNAL_SECRET").encode("utf-8")
    return hmac.compare_digest((given or "").encode("utf-8"), expected)


def from_gateway(x_internal_secret: str = Header(default=""), x_player_id: str = Header(default="")):
    if not secret_matches(x_internal_secret) or not x_player_id:
        raise HTTPException(403, "Only the gateway may call this.")
    return x_player_id


def internal_only(x_internal_secret: str = Header(default="")):
    if not secret_matches(x_internal_secret):
        raise HTTPException(403, "Only the gateway may call this.")
    return True


def report_result(game, player_id, game_ref, outcome, points, effort):
    gateway = setting("GATEWAY_URL", "")
    if not gateway:
        return False
    import httpx

    body = {"game": game, "player_id": player_id, "game_ref": game_ref,
            "outcome": outcome, "points": points, "effort": effort}
    try:
        headers = {"x-internal-secret": setting("INTERNAL_SECRET")}
    except RuntimeError:
        return False
    for attempt in range(RESULT_TRIES):
        try:
            reply = httpx.post(gateway.rstrip("/") + "/internal/results", json=body,
                               headers=headers, timeout=RESULT_TIMEOUT_SECONDS)
            if reply.status_code < 300:
                return True
            if 400 <= reply.status_code < 500:
                return False
        except Exception:
            pass
        if attempt < RESULT_TRIES - 1:
            time.sleep(0.2 * (attempt + 1))
    return False


def data_dir():
    folder = Path(setting("ARCADE_DATA_DIR", str(ROOT / "data_runtime")))
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def game_db_path(game):
    url = setting("GAMES_DATABASE_URL", "")
    if url.startswith("sqlite:///"):
        path = Path(url[len("sqlite:///"):])
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
    return data_dir() / f"{game}.db"


def bind_host():
    return setting("ARCADE_BIND_HOST", "127.0.0.1")
