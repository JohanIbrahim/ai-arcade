import base64
import json
import time

import fakeredis
import jwt
import pytest
from fastapi import HTTPException
from sqlalchemy import select

import accounts
import config
import limits
import security
from conftest import OTHER_PASSWORD, PASSWORD, sign_in, token_from
from db import RefreshToken, User

WRONG = "Wrong-Password-99"


def login(client, password=WRONG, email="ada@example.com", headers=None):
    return client.post("/auth/login", json={"email": email, "password": password}, headers=headers or {})


class Clock:
    def __init__(self):
        self.now = time.time()

    def __call__(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    fake = Clock()
    monkeypatch.setattr(limits, "clock", fake)
    return fake


# ---- Rate limits -----------------------------------------------------------

def test_sixth_wrong_login_gets_429_then_recovers(client, user, clock):
    for _ in range(5):
        assert login(client).status_code == 401
    sixth = login(client)
    assert sixth.status_code == 429
    wait = int(sixth.headers["retry-after"])
    assert 1 <= wait <= 900
    assert sixth.json()["code"] == "rate_limited" and sixth.json()["retry_after"] == wait
    assert login(client, PASSWORD).status_code == 429
    clock.now += wait + 1
    assert login(client, PASSWORD).status_code == 200


def test_successful_login_clears_failures(client, user, clock):
    for _ in range(4):
        login(client)
    assert login(client, PASSWORD).status_code == 200
    for _ in range(4):
        assert login(client).status_code == 401
    assert login(client, PASSWORD).status_code == 200


def test_login_limit_is_per_ip_and_email(client, db, user, clock):
    accounts.register(db, "bob@example.com", "bob_b", OTHER_PASSWORD, OTHER_PASSWORD)
    for _ in range(5):
        login(client)
    assert login(client).status_code == 429
    assert login(client, OTHER_PASSWORD, email="bob@example.com").status_code == 200


def test_register_limit(client, clock):
    statuses = []
    for number in range(11):
        reply = client.post("/auth/register", json={"email": f"p{number}@example.com", "username": f"player_{number}",
                                                    "password": PASSWORD, "password_again": PASSWORD})
        statuses.append(reply.status_code)
    assert statuses[:10] == [201] * 10 and statuses[10] == 429


def test_forgot_limit(client, user, sent_mail, clock):
    replies = [client.post("/auth/forgot", json={"email": "ada@example.com"}).status_code for _ in range(4)]
    assert replies == [200, 200, 200, 429]


def test_spoofed_forwarded_for_ignored_without_trusted_proxy(client, user, clock):
    for number in range(5):
        login(client, headers={"x-forwarded-for": f"10.0.0.{number}"})
    assert login(client, headers={"x-forwarded-for": "10.9.9.9"}).status_code == 429


def test_forwarded_for_trusted_only_from_own_proxy(monkeypatch):
    class Peer:
        def __init__(self, host):
            self.host = host

    class FakeRequest:
        def __init__(self, peer, forwarded):
            self.client = Peer(peer)
            self.headers = {"x-forwarded-for": forwarded}

    monkeypatch.setenv("TRUSTED_PROXIES", "172.18.0.0/16")
    assert limits.client_ip(FakeRequest("172.18.0.5", "1.2.3.4, 172.18.0.9")) == "1.2.3.4"
    assert limits.client_ip(FakeRequest("8.8.8.8", "1.2.3.4")) == "8.8.8.8"


def test_redis_backend_with_hashed_keys(monkeypatch, clock):
    server = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr(limits, "store", limits.RedisStore(server))
    who = "127.0.0.1:ada@example.com"
    for _ in range(5):
        limits.take("login", who)
    with pytest.raises(HTTPException) as caught:
        limits.take("login", who)
    assert caught.value.status_code == 429 and "Retry-After" in caught.value.headers
    keys = server.keys("*")
    assert keys and all("ada@example.com" not in key and "127.0.0.1" not in key for key in keys)
    limits.clear_limit("login", who)
    limits.take("login", who)


def test_daily_action_cap(monkeypatch, clock):
    monkeypatch.setattr(config, "DAILY_MODEL_ACTIONS", 3)
    for _ in range(3):
        limits.take_daily_model_action("TQ-AAAA2222")
    with pytest.raises(HTTPException) as caught:
        limits.take_daily_model_action("TQ-AAAA2222")
    assert caught.value.status_code == 429 and caught.value.detail["code"] == "budget_exhausted"
    limits.take_daily_model_action("TQ-BBBB3333")
    clock.now += 86400
    limits.take_daily_model_action("TQ-AAAA2222")


def test_daily_token_cap(monkeypatch, clock):
    monkeypatch.setattr(config, "DAILY_MODEL_TOKENS", 1000)
    limits.take_daily_model_action("TQ-CCCC4444")
    limits.record_daily_tokens("TQ-CCCC4444", 1000)
    with pytest.raises(HTTPException) as caught:
        limits.take_daily_model_action("TQ-CCCC4444")
    assert caught.value.detail["code"] == "budget_exhausted"


# ---- JWT ---------------------------------------------------------------------

def test_login_sets_httponly_cookies_and_claims(client, user):
    reply = sign_in(client)
    cookies = reply.headers.get_list("set-cookie")
    access = next(c for c in cookies if c.startswith("access_token="))
    refresh = next(c for c in cookies if c.startswith("refresh_token="))
    for cookie in (access, refresh):
        assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Secure" not in cookie
    assert "Path=/api/auth/refresh" in refresh
    claims = jwt.decode(client.cookies["access_token"], options={"verify_signature": False})
    assert isinstance(claims["sub"], str) and claims["sub"] == str(user.id)
    assert set(claims) >= {"sub", "iat", "exp", "jti", "role", "ver"}
    assert claims["exp"] - claims["iat"] == 15 * 60
    assert "email" not in json.dumps(claims) and "ada@" not in json.dumps(claims)


def test_secure_cookie_over_https(client, user, monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXIES", "testclient")
    reply = client.post("https://testserver/auth/login", json={"email": "ada@example.com", "password": PASSWORD})
    assert all("Secure" in cookie for cookie in reply.headers.get_list("set-cookie"))


def test_me_returns_public_fields_only(client, user):
    assert client.get("/api/me").status_code == 401
    sign_in(client)
    reply = client.get("/api/me")
    assert reply.json() == {"id": user.id, "username": "ada_l", "game_id": user.game_id, "role": "player"}
    assert reply.headers["cache-control"] == "no-store"


def test_tampered_token_refused(client, user):
    sign_in(client)
    token = client.cookies["access_token"]
    header, payload, signature = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    claims["role"] = "admin"
    forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    client.cookies.set("access_token", f"{header}.{forged}.{signature}")
    reply = client.get("/api/me")
    assert reply.status_code == 401 and reply.json() == {"message": "Invalid or expired session.",
                                                          "code": "unauthorized"}


def test_alg_none_token_refused(client, user):
    def part(data):
        return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")

    now = int(time.time())
    token = part({"alg": "none", "typ": "JWT"}) + "." + part(
        {"sub": str(user.id), "iat": now, "exp": now + 900, "jti": "x", "role": "player", "ver": 0}) + "."
    client.cookies.set("access_token", token)
    assert client.get("/api/me").status_code == 401


def test_token_signed_with_other_secret_refused(client, user):
    now = int(time.time())
    token = jwt.encode({"sub": str(user.id), "iat": now, "exp": now + 900, "jti": "x", "ver": 0},
                       "another-secret-another-secret-123456", algorithm="HS256")
    client.cookies.set("access_token", token)
    assert client.get("/api/me").status_code == 401


def test_expired_token_refused(client, user, monkeypatch):
    monkeypatch.setattr(security, "clock", lambda: time.time() - (15 + 5) * 60)
    client.cookies.set("access_token", security.make_access_token(user))
    monkeypatch.setattr(security, "clock", time.time)
    assert client.get("/api/me").status_code == 401


def test_logout_denylists_jti_immediately(client, user):
    sign_in(client)
    token = client.cookies["access_token"]
    assert client.post("/auth/logout").status_code == 200
    client.cookies.set("access_token", token)
    assert client.get("/api/me").status_code == 401


def test_logout_revokes_refresh_token(client, db, user):
    sign_in(client)
    refresh = client.cookies["refresh_token"]
    client.post("/auth/logout")
    client.cookies.set("refresh_token", refresh, path="/api/auth/refresh")
    assert client.post("/api/auth/refresh").status_code == 401


def test_logout_all_kills_other_sessions(client, user):
    from fastapi.testclient import TestClient

    import main

    with TestClient(main.app) as other:
        sign_in(other)
        sign_in(client)
        assert client.post("/auth/logout-all").status_code == 200
        assert other.get("/api/me").status_code == 401


def test_password_reset_invalidates_old_jwt(client, db, user, sent_mail):
    sign_in(client)
    old = client.cookies["access_token"]
    client.post("/auth/forgot", json={"email": "ada@example.com"})
    token = token_from(sent_mail[0][1])
    assert client.post("/auth/reset", json={"token": token, "password": OTHER_PASSWORD,
                                            "password_again": OTHER_PASSWORD}).status_code == 200
    client.cookies.set("access_token", old)
    assert client.get("/api/me").status_code == 401


def test_refresh_rotation_works(client, user):
    sign_in(client)
    first_refresh = client.cookies["refresh_token"]
    reply = client.post("/api/auth/refresh")
    assert reply.status_code == 200
    assert client.cookies["refresh_token"] != first_refresh
    assert client.get("/api/me").status_code == 200


def test_refresh_reuse_is_theft(client, db, user):
    sign_in(client)
    stolen = client.cookies["refresh_token"]
    assert client.post("/api/auth/refresh").status_code == 200
    assert client.get("/api/me").status_code == 200
    good_session = dict(client.cookies)
    client.cookies.set("refresh_token", stolen, path="/api/auth/refresh")
    assert client.post("/api/auth/refresh").status_code == 401
    db.expire_all()
    assert all(row.revoked_at is not None for row in db.scalars(select(RefreshToken)))
    assert db.get(User, user.id).token_version == 1
    client.cookies.clear()
    client.cookies.set("access_token", good_session["access_token"])
    assert client.get("/api/me").status_code == 401


def test_refresh_hash_only_stored(client, db, user):
    sign_in(client)
    refresh = client.cookies["refresh_token"]
    hashes = db.scalars(select(RefreshToken.token_hash)).all()
    assert accounts.digest(refresh) in hashes and refresh not in hashes


def test_deleted_player_token_refused(client, db, user):
    sign_in(client)
    token = client.cookies["access_token"]
    db.delete(db.get(User, user.id))
    db.commit()
    client.cookies.set("access_token", token)
    assert client.get("/api/me").status_code == 401


def test_short_jwt_secret_refused(monkeypatch, user):
    monkeypatch.setenv("JWT_SECRET", "too-short")
    with pytest.raises(RuntimeError, match="32 bytes"):
        security.make_access_token(user)
