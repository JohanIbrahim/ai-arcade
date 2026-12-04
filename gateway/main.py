from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import accounts
import config
import limits
import mailer
import security
from db import User, get_db, init_db
from security import signed_in
from service import add_error_handlers, add_request_context, error_body

LONG = 1024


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


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


app = FastAPI(title="AI Arcade gateway", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
add_error_handlers(app)
add_request_context(app)


@app.exception_handler(accounts.AccountError)
async def on_account_error(request, exc):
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
def health():
    return {"status": "ok", "service": "gateway"}


@app.post("/auth/register", status_code=201)
def register(body: RegisterBody, request: Request, db: Session = Depends(get_db)):
    limits.take("register", limits.client_ip(request))
    user = accounts.register(db, body.email, body.username, body.password, body.password_again)
    return public_user(user)


@app.post("/auth/login")
def login(body: LoginBody, request: Request, response: Response, db: Session = Depends(get_db)):
    who = f"{limits.client_ip(request)}:{(body.email or '').strip().lower()}"
    limits.take("login", who)
    user = accounts.login(db, body.email, body.password)
    limits.clear_limit("login", who)
    after_login(request, response, db, user)
    return public_user(user)


@app.post("/auth/forgot")
def forgot(body: ForgotBody, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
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
def delete_account(body: DeleteBody, request: Request, response: Response, user: User = Depends(signed_in),
                   db: Session = Depends(get_db)):
    user = db.get(User, user.id)
    accounts.delete_account(db, user, body.password)
    security.clear_session_cookies(request, response)
    return {"message": "Your account and its data are deleted."}
