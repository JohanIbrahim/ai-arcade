import hashlib
import re
import secrets
import threading
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

import config
import mailer
from db import ResetToken, User, aware, bump_token_version, now

hasher = PasswordHasher()
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(16))

LOGIN_FAILED = "Email or password is wrong."
RESET_SENT = "If that email has an account, a link is on its way."
BAD_RESET = "This reset link is not valid any more. Ask for a new one."
WRONG_CURRENT = "Your current password is wrong."


class AccountError(Exception):
    def __init__(self, message, status=400, code="bad_request"):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def clean_email(email):
    try:
        return validate_email((email or "").strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        raise AccountError("Type a real email address.", code="bad_email")


def check_username(username):
    name = (username or "").strip()
    if not re.fullmatch(config.USERNAME_PATTERN, name):
        raise AccountError("A username is 3 to 20 letters, numbers or underscores.", code="bad_username")
    lowered = name.lower()
    if lowered in config.RESERVED_NAMES or any(part in lowered for part in config.BLOCKED_FRAGMENTS):
        raise AccountError("That username is not allowed. Pick another one.", code="bad_username")
    return name


def check_password(password, email, username):
    password = password or ""
    if len(password) < config.MIN_PASSWORD:
        raise AccountError(f"Your password needs at least {config.MIN_PASSWORD} characters.", code="weak_password")
    if len(password) > config.MAX_PASSWORD:
        raise AccountError(f"Your password can have at most {config.MAX_PASSWORD} characters.", code="weak_password")
    lowered = password.lower()
    if lowered in config.COMMON_PASSWORDS:
        raise AccountError("That password is too common. Pick one that is harder to guess.", code="weak_password")
    if lowered == (email or "").strip().lower():
        raise AccountError("Your password cannot be the same as your email.", code="weak_password")
    if lowered == (username or "").strip().lower():
        raise AccountError("Your password cannot be the same as your username.", code="weak_password")
    return password


def check_again(password, again):
    if not secrets.compare_digest((password or "").encode("utf-8"), (again or "").encode("utf-8")):
        raise AccountError("The two passwords do not match.", code="mismatch")


def hash_password(password):
    return hasher.hash(password)


def password_ok(user, password):
    try:
        hasher.verify(user.password_hash if user else DUMMY_HASH, password or "")
    except (VerificationError, InvalidHashError):
        return False
    return user is not None


def find_by_email(db, email):
    text = (email or "").strip().lower()
    if not text:
        return None
    return db.scalar(select(User).where(func.lower(User.email) == text))


def save_or_taken(db, message="That email or username is taken."):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AccountError(message, 409, "taken")


def register(db, email, username, password, again):
    email = clean_email(email)
    username = check_username(username)
    check_password(password, email, username)
    check_again(password, again)
    user = User(email=email, username=username, password_hash=hash_password(password))
    db.add(user)
    save_or_taken(db)
    db.refresh(user)
    return user


def login(db, email, password):
    user = find_by_email(db, email)
    if not password_ok(user, password):
        raise AccountError(LOGIN_FAILED, 401, "bad_credentials")
    if hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
        db.commit()
    return user


def background_send(to, link):
    threading.Thread(target=mailer.send_reset_link, args=(to, link), daemon=True).start()


def request_reset(db, email, send=None):
    send = send or background_send
    user = find_by_email(db, email)
    token = secrets.token_urlsafe(32)
    if user is None:
        return RESET_SENT
    db.add(ResetToken(token_hash=digest(token), user_id=user.id,
                      expires_at=now() + timedelta(minutes=config.RESET_MINUTES)))
    db.commit()
    send(user.email, f"{config.SITE_URL.rstrip('/')}/reset#token={token}")
    return RESET_SENT


def reset_password(db, token, new_password, again=None):
    row = db.get(ResetToken, digest(token or ""))
    if row is None or row.used_at is not None or aware(row.expires_at) <= now():
        raise AccountError(BAD_RESET, 400, "bad_token")
    user = db.get(User, row.user_id)
    if user is None:
        raise AccountError(BAD_RESET, 400, "bad_token")
    check_password(new_password, user.email, user.username)
    if again is not None:
        check_again(new_password, again)
    row.used_at = now()
    user.password_hash = hash_password(new_password)
    db.commit()
    bump_token_version(db, user)
    return user


def require_current(user, current_password):
    if not password_ok(user, current_password):
        raise AccountError(WRONG_CURRENT, 403, "bad_credentials")


def change_password(db, user, current_password, new_password, again):
    require_current(user, current_password)
    check_password(new_password, user.email, user.username)
    check_again(new_password, again)
    user.password_hash = hash_password(new_password)
    db.commit()
    bump_token_version(db, user)
    return user


def change_username(db, user, current_password, new_username):
    require_current(user, current_password)
    username = check_username(new_username)
    user.username = username
    save_or_taken(db, "That username is taken.")
    db.refresh(user)
    return user


def delete_account(db, user, current_password):
    require_current(user, current_password)
    db.delete(user)
    db.commit()
    return True


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()
