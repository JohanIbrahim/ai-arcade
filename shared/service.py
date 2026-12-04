import logging
import re
import time

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, Field
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

import fake_model
import logs
import recorder
import tracing
from arcade import internal_only, is_fake, llm_settings

log = logging.getLogger("arcade.service")
REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")

STATUS_CODES = {
    400: "bad_request", 401: "not_signed_in", 403: "forbidden", 404: "not_found",
    405: "not_allowed", 409: "conflict", 413: "too_large", 422: "invalid_input",
    429: "too_many_requests", 502: "bad_gateway", 503: "unavailable", 504: "timeout",
}


class FakeControls(BaseModel):
    reset: bool = False
    overrides: dict[str, str | None] | None = None
    failures: dict[str, str | None] | None = None
    clock_offset: float | None = Field(default=None, ge=-3600, le=3600)


def new_request_id():
    return logs.new_request_id()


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


def note_refusal(request, code, **fields):
    """Remember why a request was refused, for the one log line the request middleware writes."""
    request.state.refusal = {"code": code, **fields}


def refusal_event(status, code, path):
    if status == 429:
        return "budget_exhausted" if code == "budget_exhausted" else "rate_limited"
    if code in ("budget_exceeded", "budget_exhausted"):
        return code
    if status == 401:
        return "login_failed" if path.rstrip("/").endswith("/auth/login") else "token_rejected"
    if status in (400, 413, 422):
        return "invalid_input"
    if status == 403:
        return "forbidden"
    if status >= 500:
        return "server_error"
    return "request_refused"


def add_error_handlers(app):
    @app.exception_handler(StarletteHTTPException)
    async def on_http_error(request, exc):
        response = http_error_response(exc)
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        note_refusal(request, detail.get("code", STATUS_CODES.get(exc.status_code, "error")))
        return response

    @app.exception_handler(RequestValidationError)
    async def on_validation_error(request, exc):
        fields = sorted({str(error.get("loc", ["?"])[-1]) for error in exc.errors()})
        note_refusal(request, "invalid_input", fields=fields)
        return validation_error_response(exc)

    @app.exception_handler(Exception)
    async def on_unexpected(request, exc):
        note_refusal(request, "server_error", error=type(exc).__name__)
        log.error("unexpected error on %s %s: %s", request.method, request.url.path, type(exc).__name__)
        return JSONResponse(error_body("Something went wrong on our side. Please try again.", "server_error"),
                            status_code=500)


def clean_request_id(value):
    return value if value and REQUEST_ID.fullmatch(value) else new_request_id()


def tokens_for(request_id):
    return sum(int(call.get("input_tokens") or 0) + int(call.get("output_tokens") or 0)
               for call in recorder.get_calls() if call.get("request_id") == request_id)


def player_of(request, trust_player_header):
    if trust_player_header:
        return request.headers.get("x-player-id") or None
    return getattr(request.state, "player_id", None)


def log_request(request, status, started, trust_player_header):
    path = request.url.path
    refusal = getattr(request.state, "refusal", None) or {}
    fields = {"method": request.method, "path": path, "status": status,
              "latency_ms": int(round((time.time() - started) * 1000)),
              "player_id": player_of(request, trust_player_header)}
    if status >= 400:
        code = refusal.get("code") or STATUS_CODES.get(status, "error")
        extra = {key: value for key, value in refusal.items() if key != "code"}
        level = "ERROR" if status >= 500 else "WARNING"
        logs.log_event(level, refusal_event(status, code, path), code=code, outcome="rejected", **fields, **extra)
    else:
        level = "DEBUG" if path in ("/health", "/api/health") else "INFO"
        logs.log_event(level, "request", outcome="ok", **fields)


def add_request_context(app, count_tokens=False, trust_player_header=True):
    @app.middleware("http")
    async def context_middleware(request: Request, call_next):
        started = time.time()
        request_id = clean_request_id(request.headers.get("x-request-id"))
        run = request.headers.get("x-run-number") or None
        player = request.headers.get("x-player-id") if trust_player_header else None
        tokens = (recorder.current_request_id.set(request_id), recorder.current_run.set(run),
                  recorder.current_player.set(player or None))
        try:
            with tracing.span(f"{request.method} {request.url.path}", http_method=request.method,
                              http_path=request.url.path):
                response = await call_next(request)
            log_request(request, response.status_code, started, trust_player_header)
        except Exception:
            log_request(request, 500, started, trust_player_header)
            raise
        finally:
            recorder.current_request_id.reset(tokens[0])
            recorder.current_run.reset(tokens[1])
            recorder.current_player.reset(tokens[2])
        response.headers["x-request-id"] = request_id
        if count_tokens:
            response.headers["x-model-tokens"] = str(tokens_for(request_id))
        return response


def make_app(game, purge=None, clock_hook=None):
    logs.set_service(game)
    app = FastAPI(title=f"AI Arcade {game}", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.clock_hook = clock_hook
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

    @app.delete("/internal/prompts", dependencies=[Depends(internal_only)])
    def clear_prompts():
        if not is_fake():
            return JSONResponse(error_body("Prompts are only kept with the practice model.", "not_found"),
                                status_code=404)
        fake_model.clear_prompts()
        return {"cleared": True}

    @app.post("/internal/fake", dependencies=[Depends(internal_only)])
    def fake_controls(body: FakeControls):
        """Practice-model controls for the eval harness: overrides, failures, clock. Refused with a real model."""
        if not is_fake():
            return JSONResponse(error_body("Only available with the practice model.", "not_found"),
                                status_code=404)
        if body.reset:
            fake_model.clear_overrides()
            fake_model.clear_failures()
            if app.state.clock_hook:
                app.state.clock_hook(0.0)
        for step, value in (body.overrides or {}).items():
            fake_model.set_override(game, step, value)
        for step, kind in (body.failures or {}).items():
            fake_model.set_failure(game, step, kind)
        if body.clock_offset is not None:
            if not app.state.clock_hook:
                return JSONResponse(error_body("This game has no clock to move.", "not_found"), status_code=404)
            app.state.clock_hook(float(body.clock_offset))
        return {"ok": True}

    @app.delete("/internal/players/{player_id}", dependencies=[Depends(internal_only)])
    def delete_player(player_id: str):
        removed = purge(player_id) if purge else 0
        return {"purged": True, "removed": removed or 0}

    return app
