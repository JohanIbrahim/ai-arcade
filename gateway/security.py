import secrets
import time
import uuid
from datetime import timedelta

import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy import update
from sqlalchemy.orm import Session

import config
import limits
import logs
from accounts import digest
from arcade import setting
from db import RefreshToken, User, aware, bump_token_version, get_db, now

clock = time.time

SESSION_FAILED = {"message": "Invalid or expired session.", "code": "unauthorized"}


def unauthorized():
    return HTTPException(401, dict(SESSION_FAILED))


def jwt_secret():
    secret = setting("JWT_SECRET")
    if len(secret.encode("utf-8")) < config.MIN_JWT_SECRET_BYTES:
        raise RuntimeError("JWT_SECRET must be at least 32 bytes. Generate one with: python -c "
                           "\"import secrets; print(secrets.token_hex(32))\"")
    return secret


def make_access_token(user, family=None):
    issued = int(clock())
    claims = {
        "sub": str(user.id),
        "iat": issued,
        "exp": issued + config.ACCESS_MINUTES * 60,
        "jti": uuid.uuid4().hex,
        "role": user.role,
        "ver": user.token_version,
    }
    if family:
        claims["sid"] = family
    return jwt.encode(claims, jwt_secret(), algorithm=config.JWT_ALGORITHM)


def read_token(token):
    if not token:
        raise unauthorized()
    try:
        return jwt.decode(token, jwt_secret(), algorithms=[config.JWT_ALGORITHM],
                          options={"require": ["exp", "sub", "jti", "ver"]})
    except jwt.InvalidTokenError:
        raise unauthorized()


def make_refresh_token(db, user, family=None):
    token = secrets.token_urlsafe(32)
    db.add(RefreshToken(token_hash=digest(token), user_id=user.id, family_id=family or uuid.uuid4().hex,
                        expires_at=now() + timedelta(days=config.REFRESH_DAYS)))
    db.commit()
    return token


def new_session(db, user):
    family = uuid.uuid4().hex
    refresh = make_refresh_token(db, user, family)
    return make_access_token(user, family), refresh


def revoke_family(db, family_id):
    db.execute(update(RefreshToken).where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
               .values(revoked_at=now()))
    db.commit()


def rotate_refresh_token(db, token):
    row = db.get(RefreshToken, digest(token or ""))
    if row is None or row.revoked_at is not None or aware(row.expires_at) <= now():
        raise unauthorized()
    if row.used_at is not None:
        revoke_family(db, row.family_id)
        revoke_player(db, row.user_id)
        user = db.get(User, row.user_id)
        logs.log_event("WARNING", "refresh_token_reused", player_id=user.game_id if user else None,
                       outcome="rejected")
        raise unauthorized()
    user = db.get(User, row.user_id)
    if user is None:
        raise unauthorized()
    row.used_at = now()
    db.commit()
    refresh = make_refresh_token(db, user, row.family_id)
    return user, make_access_token(user, row.family_id), refresh


def revoke_player(db, user_id):
    user = db.get(User, user_id)
    if user is None:
        return None
    return bump_token_version(db, user)


def current_claims(request):
    claims = read_token(request.cookies.get(config.ACCESS_COOKIE, ""))
    if limits.is_denied(claims["jti"]):
        raise unauthorized()
    return claims


def current_player(request, db):
    claims = current_claims(request)
    try:
        user = db.get(User, int(claims["sub"]))
    except (TypeError, ValueError):
        raise unauthorized()
    if user is None or user.token_version != claims["ver"]:
        raise unauthorized()
    request.state.claims = claims
    request.state.player = user
    request.state.player_id = user.game_id
    return user


def signed_in(request: Request, db: Session = Depends(get_db)):
    return current_player(request, db)


def cookie_secure(request):
    mode = setting("COOKIE_SECURE", "auto").lower()
    if mode == "always":
        return True
    if mode == "never":
        return False
    return limits.request_is_https(request)


def set_session_cookies(request, response, access, refresh):
    secure = cookie_secure(request)
    response.set_cookie(config.ACCESS_COOKIE, access, max_age=config.ACCESS_MINUTES * 60, path="/",
                        httponly=True, samesite="lax", secure=secure)
    response.set_cookie(config.REFRESH_COOKIE, refresh, max_age=config.REFRESH_DAYS * 86400,
                        path=config.COOKIE_REFRESH_PATH, httponly=True, samesite="lax", secure=secure)


def clear_session_cookies(request, response):
    secure = cookie_secure(request)
    response.delete_cookie(config.ACCESS_COOKIE, path="/", httponly=True, samesite="lax", secure=secure)
    response.delete_cookie(config.REFRESH_COOKIE, path=config.COOKIE_REFRESH_PATH, httponly=True,
                           samesite="lax", secure=secure)


def end_session(request, db):
    try:
        claims = read_token(request.cookies.get(config.ACCESS_COOKIE, ""))
    except HTTPException:
        claims = None
    if claims:
        limits.deny_token(claims["jti"], int(claims["exp"] - clock()) + 1)
        if claims.get("sid"):
            revoke_family(db, claims["sid"])
    refresh = request.cookies.get(config.REFRESH_COOKIE)
    if refresh:
        row = db.get(RefreshToken, digest(refresh))
        if row is not None:
            revoke_family(db, row.family_id)
