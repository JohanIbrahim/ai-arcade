import json
import re

import httpx
from fastapi import HTTPException
from fastapi.responses import JSONResponse, StreamingResponse

from arcade import setting

SERVICES = {
    "mystery": setting("MYSTERY_URL", "http://127.0.0.1:8301"),
    "kitchen": setting("KITCHEN_URL", "http://127.0.0.1:8302"),
    "quiz": setting("QUIZ_URL", "http://127.0.0.1:8303"),
}
TIMEOUT_SECONDS = 60
HEALTH_TIMEOUT_SECONDS = 2
ALLOWED_PATHS = {
    "mystery": ["POST games", "GET games/{id}", "POST games/{id}/ask", "POST games/{id}/ask/stream",
                "POST games/{id}/search", "POST games/{id}/files", "POST games/{id}/present",
                "POST games/{id}/accuse", "POST games/{id}/confirm"],
    "kitchen": ["POST orders", "GET orders/{id}", "POST rounds", "GET rounds/{id}", "POST rounds/{id}/ready",
                "POST rounds/{id}/basket", "POST rounds/{id}/submit"],
    "quiz": ["POST games", "GET games/{id}", "POST games/{id}/next", "POST games/{id}/answer",
             "POST games/{id}/wager", "POST games/{id}/finish"],
}
NEW_GAME_PATHS = {"games", "orders", "rounds"}
# Plain-code actions that never call a model (Decision 126/127): they still count against the per-minute action
# limit, but not against the daily model-action cap, so saving a basket or locking a wager cannot drain it.
NO_MODEL_PATHS = {"kitchen": {"rounds", "rounds/{id}/ready", "rounds/{id}/basket"},
                  "quiz": {"games/{id}/wager"}}
ID_SEGMENT = re.compile(r"[A-Za-z0-9_-]{1,64}")
SAFE_SEGMENT = re.compile(r"[a-z]{1,20}")
FORWARD_RESPONSE_HEADERS = {"retry-after", "x-request-id"}
TRANSPORT = None

UNAVAILABLE = {"message": "This game is not running right now. Try again in a minute.", "code": "game_unavailable"}
TIMED_OUT = {"message": "The game took too long to answer. Try again.", "code": "game_timeout"}
BROKEN = {"message": "The game had a problem. Try again.", "code": "game_error"}


def not_found():
    return HTTPException(404, {"message": "Not found.", "code": "not_found"})


def segments(path):
    if not path or any(mark in path for mark in ("..", "//", "\\", "?", "#", "%", ";")):
        return None
    parts = path.strip("/").split("/")
    return parts if all(parts) else None


def allowed(game, path, method="GET"):
    parts = segments(path)
    if parts is None or game not in ALLOWED_PATHS:
        return False
    for entry in ALLOWED_PATHS[game]:
        rule_method, pattern = entry.split(" ", 1)
        if rule_method != method.upper():
            continue
        rule = pattern.split("/")
        if len(rule) != len(parts):
            continue
        if all((ID_SEGMENT.fullmatch(part) if want == "{id}" else part == want) for want, part in zip(rule, parts)):
            return True
    return False


def is_new_game(path, method):
    return method.upper() == "POST" and path.strip("/") in NEW_GAME_PATHS


def uses_model(game, path):
    """False for the plain-code POSTs in NO_MODEL_PATHS (ids replaced by {id} before matching)."""
    parts = segments(path) or []
    shape = "/".join("{id}" if index == 1 else part for index, part in enumerate(parts))
    return shape not in NO_MODEL_PATHS.get(game, set())


def internal_headers(player, request_id=None, run_number=None):
    headers = {"x-internal-secret": setting("INTERNAL_SECRET"), "x-player-id": player.game_id,
               "content-type": "application/json"}
    if request_id:
        headers["x-request-id"] = request_id
    if run_number:
        headers["x-run-number"] = str(run_number)
    return headers


def client(timeout=TIMEOUT_SECONDS):
    options = {"timeout": timeout}
    if TRANSPORT is not None:
        options["transport"] = TRANSPORT
    return httpx.AsyncClient(**options)


def upstream_body(reply):
    try:
        return reply.json()
    except (json.JSONDecodeError, ValueError):
        return None


def shaped(body):
    return isinstance(body, dict) and isinstance(body.get("message"), str) and isinstance(body.get("code"), str)


async def forward(game, path, method, player, body, request_id=None, run_number=None):
    if game not in SERVICES or not allowed(game, path, method):
        raise not_found()
    url = SERVICES[game].rstrip("/") + "/" + path.strip("/")
    try:
        async with client() as http:
            reply = await http.request(method.upper(), url, headers=internal_headers(player, request_id, run_number),
                                       content=json.dumps(body) if body is not None and method.upper() != "GET"
                                       else None)
    except httpx.TimeoutException:
        return JSONResponse(TIMED_OUT, status_code=504)
    except httpx.HTTPError:
        return JSONResponse(UNAVAILABLE, status_code=503)
    data = upstream_body(reply)
    headers = {name: value for name, value in reply.headers.items() if name.lower() in FORWARD_RESPONSE_HEADERS}
    headers["Cache-Control"] = "no-store"
    if reply.status_code >= 400:
        if not shaped(data):
            data = dict(BROKEN) if reply.status_code >= 500 else {"message": "That did not work.", "code": "error"}
        data = {key: data[key] for key in ("message", "code", "retry_after") if key in data}
        status = reply.status_code if reply.status_code < 500 or reply.status_code in (503, 504) else 502
        return JSONResponse(data, status_code=status, headers=headers)
    if data is None:
        return JSONResponse(dict(BROKEN), status_code=502)
    response = JSONResponse(data, status_code=reply.status_code, headers=headers)
    response.model_tokens = int(reply.headers.get("x-model-tokens", "0") or 0)
    return response


async def forward_stream(game, path, method, player, body, request_id=None, run_number=None):
    if game not in SERVICES or not allowed(game, path, method):
        raise not_found()
    url = SERVICES[game].rstrip("/") + "/" + path.strip("/")

    async def events():
        try:
            async with client() as http:
                async with http.stream(method.upper(), url, headers=internal_headers(player, request_id, run_number),
                                       content=json.dumps(body or {})) as reply:
                    if reply.status_code >= 400:
                        data = upstream_body(httpx.Response(reply.status_code, content=await reply.aread()))
                        error = data if shaped(data) else BROKEN
                        yield f"data: {json.dumps({'type': 'error', 'message': error['message'], 'code': error['code']})}\n\n"
                        return
                    async for chunk in reply.aiter_text():
                        yield chunk
        except httpx.TimeoutException:
            yield f"data: {json.dumps({'type': 'error', **TIMED_OUT})}\n\n"
        except httpx.HTTPError:
            yield f"data: {json.dumps({'type': 'error', **UNAVAILABLE})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


async def probe(game):
    """A game's own /health: whether it is up and which model provider it is really running (no secrets)."""
    try:
        async with client(HEALTH_TIMEOUT_SECONDS) as http:
            reply = await http.get(SERVICES[game].rstrip("/") + "/health")
    except httpx.HTTPError:
        return {"available": False, "provider": None, "model": None}
    if reply.status_code != 200:
        return {"available": False, "provider": None, "model": None}
    try:
        body = reply.json()
    except ValueError:
        body = {}
    provider = body.get("provider") if isinstance(body.get("provider"), str) else None
    model = body.get("model") if isinstance(body.get("model"), str) else None
    return {"available": True, "provider": provider, "model": model}


async def ping(game):
    return (await probe(game))["available"]


async def purge_player(player_game_id):
    gone = {}
    for game, base in SERVICES.items():
        try:
            async with client(HEALTH_TIMEOUT_SECONDS) as http:
                reply = await http.delete(f"{base.rstrip('/')}/internal/players/{player_game_id}",
                                          headers={"x-internal-secret": setting("INTERNAL_SECRET")})
            gone[game] = reply.status_code == 200
        except httpx.HTTPError:
            gone[game] = False
    return gone
