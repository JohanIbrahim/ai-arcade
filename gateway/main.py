from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import asyncio

from sqlalchemy import text

import accounts
import config
import limits
import logs
import mailer
import proxy
import recorder
import results
import security
from arcade import internal_only, is_fake, llm_settings, password_reset_on
from db import User, get_db, init_db
from security import signed_in
from service import add_error_handlers, add_request_context, error_body, note_refusal

LONG = 1024


RESET_OFF = "Password reset is off because email is not configured."


class RegisterBody(BaseModel):
    email: str = Field(max_length=320)
    username: str = Field(max_length=64)
    password: str = Field(max_length=LONG)
    password_again: str = Field(max_length=LONG)


class LoginBody(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=LONG)


class ForgotBody(BaseModel):
    email: str = Field(max_length=320)


class ResetBody(BaseModel):
    token: str = Field(max_length=256)
    password: str = Field(max_length=LONG)
    password_again: str = Field(max_length=LONG)


class ChangePasswordBody(BaseModel):
    current_password: str = Field(max_length=LONG)
    new_password: str = Field(max_length=LONG)
    new_password_again: str = Field(max_length=LONG)


class ChangeUsernameBody(BaseModel):
    current_password: str = Field(max_length=LONG)
    username: str = Field(max_length=64)


class DeleteBody(BaseModel):
    password: str = Field(max_length=LONG)


class ResultBody(BaseModel):
    game: str = Field(max_length=10)
    player_id: str = Field(max_length=64)
    game_ref: str = Field(max_length=64)
    outcome: str = Field(max_length=10)
    points: int = Field(ge=0, le=1_000_000)
    effort: int = Field(ge=0, le=1_000_000)


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


logs.set_service("gateway")
app = FastAPI(title="AI Arcade gateway", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
add_error_handlers(app)
add_request_context(app, trust_player_header=False)


@app.exception_handler(accounts.AccountError)
async def on_account_error(request, exc):
    note_refusal(request, exc.code)
    return JSONResponse(error_body(exc.message, exc.code), status_code=exc.status)


@app.middleware("http")
async def no_store(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-store")
    return response


def public_user(user):
    return {"username": user.username, "game_id": user.game_id}


def after_login(request: Request, response: Response, db, user):
    access, refresh = security.new_session(db, user)
    security.set_session_cookies(request, response, access, refresh)


@app.get("/health")
@app.get("/api/health")
async def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        database = True
    except Exception:
        database = False
    try:
        limiter = bool(limits.store.ping())
    except Exception:
        limiter = False
    probes = await asyncio.gather(*(proxy.probe(game) for game in results.GAMES))
    up = [probe["available"] for probe in probes]
    # Each game reports the provider it is really running, so the header label is checked at runtime.
    games = {game: {"available": probe["available"], "provider": probe["provider"], "model": probe["model"],
                    "practice": probe["provider"] == "fake" if probe["provider"] else None}
             for game, probe in zip(results.GAMES, probes)}
    running = {probe["provider"] for probe in probes if probe["provider"]}
    status = "ok" if database and limiter and all(up) else "degraded"
    return {"status": status, "service": "gateway", "database": database,
            "rate_limiter": {"backend": limits.store.name, "available": limiter}, "games": games,
            "model": {"provider": llm_settings()["LLM_PROVIDER"], "practice": is_fake(),
                      "games_provider": running.pop() if len(running) == 1 else ("mixed" if running else None)},
            "password_reset": password_reset_on()}


@app.post("/auth/register", status_code=201)
def register(body: RegisterBody, request: Request, db: Session = Depends(get_db)):
    limits.take("register", limits.client_ip(request))
    user = accounts.register(db, body.email, body.username, body.password, body.password_again)
    logs.log_event("INFO", "account_created", player_id=user.game_id)
    return public_user(user)


@app.post("/auth/login")
def login(body: LoginBody, request: Request, response: Response, db: Session = Depends(get_db)):
    who = f"{limits.client_ip(request)}:{(body.email or '').strip().lower()}"
    limits.take("login", who)
    user = accounts.login(db, body.email, body.password)
    limits.clear_limit("login", who)
    after_login(request, response, db, user)
    logs.log_event("INFO", "signed_in", player_id=user.game_id)
    return public_user(user)


@app.post("/auth/forgot")
def forgot(body: ForgotBody, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    if not password_reset_on():
        raise accounts.AccountError(RESET_OFF, 503, "reset_disabled")
    limits.take("forgot", f"{limits.client_ip(request)}:{(body.email or '').strip().lower()}")
    message = accounts.request_reset(db, body.email,
                                     send=lambda to, link: background.add_task(mailer.send_reset_link, to, link))
    return {"message": message}


@app.post("/auth/reset")
def reset(body: ResetBody, db: Session = Depends(get_db)):
    accounts.reset_password(db, body.token, body.password, body.password_again)
    return {"message": "Your password is changed. Sign in with the new one."}


@app.post("/auth/refresh")
@app.post("/api/auth/refresh")
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    try:
        user, access, new_refresh = security.rotate_refresh_token(db, request.cookies.get(config.REFRESH_COOKIE, ""))
    except Exception:
        security.clear_session_cookies(request, response)
        raise
    security.set_session_cookies(request, response, access, new_refresh)
    return public_user(user)


@app.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    security.end_session(request, db)
    security.clear_session_cookies(request, response)
    return {"message": "You are signed out."}


@app.post("/auth/logout-all")
def logout_all(request: Request, response: Response, user: User = Depends(signed_in),
               db: Session = Depends(get_db)):
    security.end_session(request, db)
    security.revoke_player(db, user.id)
    security.clear_session_cookies(request, response)
    return {"message": "You are signed out on every device."}


@app.get("/api/me")
@app.get("/me")
def me(user: User = Depends(signed_in)):
    return {"id": user.id, "username": user.username, "game_id": user.game_id, "role": user.role}


@app.post("/auth/change-password")
def change_password(body: ChangePasswordBody, request: Request, response: Response,
                    user: User = Depends(signed_in), db: Session = Depends(get_db)):
    user = db.get(User, user.id)
    accounts.change_password(db, user, body.current_password, body.new_password, body.new_password_again)
    after_login(request, response, db, user)
    return {"message": "Your password is changed. Other devices are signed out."}


@app.post("/auth/change-username")
def change_username(body: ChangeUsernameBody, user: User = Depends(signed_in), db: Session = Depends(get_db)):
    user = db.get(User, user.id)
    user = accounts.change_username(db, user, body.current_password, body.username)
    return public_user(user)


@app.delete("/auth/account")
async def delete_account(body: DeleteBody, request: Request, response: Response, user: User = Depends(signed_in),
                   db: Session = Depends(get_db)):
    user = db.get(User, user.id)
    game_id = user.game_id
    accounts.delete_account(db, user, body.password)
    results.invalidate()
    await proxy.purge_player(game_id)
    security.clear_session_cookies(request, response)
    return {"message": "Your account and its data are deleted."}


@app.post("/internal/results", dependencies=[Depends(internal_only)])
def internal_results(body: ResultBody, db: Session = Depends(get_db)):
    try:
        row, created = results.record_result(db, body.player_id, body.game, body.game_ref, body.outcome,
                                             body.points, body.effort)
    except results.ResultError as error:
        return JSONResponse(error_body(f"Result refused: {error}.", "bad_result"), status_code=400)
    return {"recorded": True, "created": created}


@app.get("/leaderboard/{game}")
@app.get("/api/leaderboard/{game}")
def leaderboard(game: str, user: User = Depends(signed_in), db: Session = Depends(get_db)):
    if game not in results.GAMES:
        return JSONResponse(error_body("Not found.", "not_found"), status_code=404)
    limits.take("leaderboard", user.game_id)
    return JSONResponse(results.board(db, game, user.id), headers={"Cache-Control": "no-store"})


async def body_of(request):
    raw = await request.body()
    if not raw:
        return None
    if len(raw) > 16_384:
        return "too_large"
    try:
        import json

        return json.loads(raw)
    except ValueError:
        return "bad_json"


@app.api_route("/games/{game}/{path:path}", methods=["GET", "POST"])
@app.api_route("/api/games/{game}/{path:path}", methods=["GET", "POST"])
async def play(game: str, path: str, request: Request, user: User = Depends(signed_in)):
    method = request.method.upper()
    if game not in proxy.SERVICES or not proxy.allowed(game, path, method):
        return JSONResponse(error_body("Not found.", "not_found"), status_code=404)
    body = await body_of(request)
    if body == "too_large":
        return JSONResponse(error_body("That request is too large.", "too_large"), status_code=413)
    if body == "bad_json":
        return JSONResponse(error_body("Send a JSON body.", "invalid_input"), status_code=422)
    if method == "POST":
        limits.take("new_game" if proxy.is_new_game(path, method) else "action", user.game_id)
        if proxy.uses_model(game, path):
            limits.take_daily_model_action(user.game_id)
    else:
        limits.take("read", user.game_id)
    request_id = recorder.current_request_id.get()
    run_number = request.headers.get("x-run-number")
    run_number = run_number if run_number and run_number.isdigit() else None
    if path.strip("/").endswith("ask/stream"):
        return await proxy.forward_stream(game, path, method, user, body, request_id, run_number)
    response = await proxy.forward(game, path, method, user, body, request_id, run_number)
    tokens = getattr(response, "model_tokens", 0)
    if tokens:
        limits.record_daily_tokens(user.game_id, tokens)
    return response
