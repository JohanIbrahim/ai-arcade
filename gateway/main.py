from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import accounts
import mailer
from db import get_db, init_db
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
    email: str = Field(max_length=320)
    current_password: str = Field(max_length=LONG)
    new_password: str = Field(max_length=LONG)
    new_password_again: str = Field(max_length=LONG)


class ChangeUsernameBody(BaseModel):
    email: str = Field(max_length=320)
    current_password: str = Field(max_length=LONG)
    username: str = Field(max_length=64)


class DeleteBody(BaseModel):
    email: str = Field(max_length=320)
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


def after_login(request: Request, response: Response, user):
    return None


def account_owner(db, email, password):
    user = accounts.find_by_email(db, email)
    accounts.require_current(user, password)
    return user


@app.get("/health")
def health():
    return {"status": "ok", "service": "gateway"}


@app.post("/auth/register", status_code=201)
def register(body: RegisterBody, db: Session = Depends(get_db)):
    user = accounts.register(db, body.email, body.username, body.password, body.password_again)
    return public_user(user)


@app.post("/auth/login")
def login(body: LoginBody, request: Request, response: Response, db: Session = Depends(get_db)):
    user = accounts.login(db, body.email, body.password)
    after_login(request, response, user)
    return public_user(user)


@app.post("/auth/forgot")
def forgot(body: ForgotBody, background: BackgroundTasks, db: Session = Depends(get_db)):
    message = accounts.request_reset(db, body.email,
                                     send=lambda to, link: background.add_task(mailer.send_reset_link, to, link))
    return {"message": message}


@app.post("/auth/reset")
def reset(body: ResetBody, db: Session = Depends(get_db)):
    accounts.reset_password(db, body.token, body.password, body.password_again)
    return {"message": "Your password is changed. Sign in with the new one."}


@app.post("/auth/change-password")
def change_password(body: ChangePasswordBody, db: Session = Depends(get_db)):
    user = account_owner(db, body.email, body.current_password)
    accounts.change_password(db, user, body.current_password, body.new_password, body.new_password_again)
    return {"message": "Your password is changed. Other devices are signed out."}


@app.post("/auth/change-username")
def change_username(body: ChangeUsernameBody, db: Session = Depends(get_db)):
    user = account_owner(db, body.email, body.current_password)
    user = accounts.change_username(db, user, body.current_password, body.username)
    return public_user(user)


@app.delete("/auth/account")
def delete_account(body: DeleteBody, db: Session = Depends(get_db)):
    user = account_owner(db, body.email, body.password)
    accounts.delete_account(db, user, body.password)
    return {"message": "Your account and its data are deleted."}
