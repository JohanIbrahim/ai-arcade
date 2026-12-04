import logging
import re
import secrets

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

import fake_model
import recorder
from arcade import internal_only, is_fake, llm_settings

log = logging.getLogger("arcade.service")
REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")

STATUS_CODES = {
    400: "bad_request", 401: "not_signed_in", 403: "forbidden", 404: "not_found",
    405: "not_allowed", 409: "conflict", 413: "too_large", 422: "invalid_input",
    429: "too_many_requests", 502: "bad_gateway", 503: "unavailable", 504: "timeout",
}


def new_request_id():
    return "req_" + secrets.token_hex(6)


def error_body(message, code, retry_after=None):
    body = {"message": message, "code": code}
    if retry_after is not None:
        body["retry_after"] = retry_after
    return body


def http_error_response(exc):
    detail = exc.detail
    if isinstance(detail, dict):
        message = str(detail.get("message", "Something went wrong."))
        code = str(detail.get("code", STATUS_CODES.get(exc.status_code, "error")))
    else:
        message = str(detail) if detail else "Something went wrong."
        code = STATUS_CODES.get(exc.status_code, "error")
    headers = dict(getattr(exc, "headers", None) or {})
    retry = headers.get("Retry-After") or headers.get("retry-after")
    retry_after = int(retry) if retry and str(retry).isdigit() else None
    return JSONResponse(error_body(message, code, retry_after), status_code=exc.status_code, headers=headers)


def validation_error_response(exc):
    fields = sorted({str(error.get("loc", ["?"])[-1]) for error in exc.errors()})
    message = "Some fields are missing or not in the right shape: " + ", ".join(fields) + "."
    return JSONResponse(error_body(message, "invalid_input"), status_code=422)


def add_error_handlers(app):
    @app.exception_handler(StarletteHTTPException)
    async def on_http_error(request, exc):
        return http_error_response(exc)

    @app.exception_handler(RequestValidationError)
    async def on_validation_error(request, exc):
        return validation_error_response(exc)

    @app.exception_handler(Exception)
    async def on_unexpected(request, exc):
        log.error("unexpected error on %s %s: %s", request.method, request.url.path, type(exc).__name__)
        return JSONResponse(error_body("Something went wrong on our side. Please try again.", "server_error"),
                            status_code=500)


def clean_request_id(value):
    return value if value and REQUEST_ID.fullmatch(value) else new_request_id()


def tokens_for(request_id):
    return sum(int(call.get("input_tokens") or 0) + int(call.get("output_tokens") or 0)
               for call in recorder.get_calls() if call.get("request_id") == request_id)


def add_request_context(app, count_tokens=False):
    @app.middleware("http")
    async def context_middleware(request: Request, call_next):
        request_id = clean_request_id(request.headers.get("x-request-id"))
        run = request.headers.get("x-run-number") or None
        player = request.headers.get("x-player-id") or None
        tokens = (recorder.current_request_id.set(request_id), recorder.current_run.set(run),
                  recorder.current_player.set(player))
        try:
            response = await call_next(request)
        finally:
            recorder.current_request_id.reset(tokens[0])
            recorder.current_run.reset(tokens[1])
            recorder.current_player.reset(tokens[2])
        response.headers["x-request-id"] = request_id
        if count_tokens:
            response.headers["x-model-tokens"] = str(tokens_for(request_id))
        return response


def make_app(game, purge=None):
    app = FastAPI(title=f"AI Arcade {game}", docs_url=None, redoc_url=None, openapi_url=None)
    add_error_handlers(app)

    add_request_context(app, count_tokens=True)

    @app.get("/health")
    def health():
        settings = llm_settings()
        return {"status": "ok", "game": game, "provider": settings["LLM_PROVIDER"], "model": settings["LLM_MODEL"]}

    @app.get("/internal/calls", dependencies=[Depends(internal_only)])
    def list_calls(run: str | None = None):
        return {"calls": recorder.get_calls(run)}

    @app.delete("/internal/calls", dependencies=[Depends(internal_only)])
    def delete_calls():
        recorder.clear_calls()
        return {"cleared": True}

    @app.get("/internal/prompts", dependencies=[Depends(internal_only)])
    def list_prompts():
        if not is_fake():
            return JSONResponse(error_body("Prompts are only shown with the practice model.", "not_found"),
                                status_code=404)
        return {"prompts": [{"game": g, "step": s, "prompt": p} for g, s, p in fake_model.PROMPTS if g == game]}

    @app.delete("/internal/players/{player_id}", dependencies=[Depends(internal_only)])
    def delete_player(player_id: str):
        removed = purge(player_id) if purge else 0
        return {"purged": True, "removed": removed or 0}

    return app
