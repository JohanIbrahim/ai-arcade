import logging
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

import accounts
import config
from conftest import OTHER_PASSWORD, PASSWORD, sign_in, token_from
from db import RefreshToken, ResetToken, User, now


def register_body(email="ada@example.com", username="ada_l", password=PASSWORD, again=None):
    return {"email": email, "username": username, "password": password,
            "password_again": password if again is None else again}


# ---- Password rules -------------------------------------------------------

def test_weak_password_refused(client):
    reply = client.post("/auth/register", json=register_body(password="short1", again="short1"))
    assert reply.status_code == 400
    assert reply.json()["code"] == "weak_password" and "at least 10" in reply.json()["message"]


def test_too_long_password_refused(client):
    long_password = "Ab3!" * 65
    reply = client.post("/auth/register", json=register_body(password=long_password))
    assert reply.status_code == 400
    assert reply.json()["code"] == "weak_password" and "at most 256" in reply.json()["message"]


def test_common_password_refused(client):
    reply = client.post("/auth/register", json=register_body(password="Password123"))
    assert reply.status_code == 400
    assert reply.json()["code"] == "weak_password" and "common" in reply.json()["message"]


def test_common_password_list_is_valid():
    assert len(config.COMMON_PASSWORDS) >= 50
    assert all(p == p.lower() and len(p) >= config.MIN_PASSWORD for p in config.COMMON_PASSWORDS)


def test_password_equal_to_email_refused():
    with pytest.raises(accounts.AccountError) as caught:
        accounts.check_password("Long.Name@Example.com", "long.name@example.com", "someone")
    assert caught.value.code == "weak_password" and "email" in caught.value.message


def test_password_equal_to_username_refused():
    with pytest.raises(accounts.AccountError) as caught:
        accounts.check_password("Player_Number_One", "p@example.com", "player_number_one")
    assert caught.value.code == "weak_password" and "username" in caught.value.message


def test_mismatched_boxes_refused(client):
    reply = client.post("/auth/register", json=register_body(again=PASSWORD + "x"))
    assert reply.status_code == 400 and reply.json()["code"] == "mismatch"


# ---- Email and username ---------------------------------------------------

def test_bad_email_refused(client):
    reply = client.post("/auth/register", json=register_body(email="not-an-email"))
    assert reply.status_code == 400 and reply.json()["code"] == "bad_email"


def test_email_trimmed_and_lowercased(client, db):
    reply = client.post("/auth/register", json=register_body(email="  Ada@Example.COM "))
    assert reply.status_code == 201
    assert db.scalar(select(User.email)) == "ada@example.com"


@pytest.mark.parametrize("name", ["ab", "a" * 21, "bad name", "bad-name", "admin", "ADMIN", "Root", "xxshitxx"])
def test_bad_usernames_refused(client, name):
    reply = client.post("/auth/register", json=register_body(username=name))
    assert reply.status_code == 400 and reply.json()["code"] == "bad_username"


def test_same_email_different_capitals_refused(client):
    assert client.post("/auth/register", json=register_body()).status_code == 201
    reply = client.post("/auth/register", json=register_body(email="ADA@Example.com", username="other_one"))
    assert reply.status_code == 409 and reply.json()["code"] == "taken"


def test_same_username_different_capitals_refused(client):
    assert client.post("/auth/register", json=register_body()).status_code == 201
    reply = client.post("/auth/register", json=register_body(email="b@example.com", username="ADA_L"))
    assert reply.status_code == 409 and reply.json()["code"] == "taken"


def test_database_itself_rejects_duplicates(db):
    db.add(User(email="Case@Example.com", username="first_one", password_hash="x"))
    db.commit()
    db.add(User(email="case@example.COM", username="second_one", password_hash="x"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    db.add(User(email="third@example.com", username="FIRST_ONE", password_hash="x"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_game_id_format(user):
    assert user.game_id.startswith("TQ-") and len(user.game_id) == 11
    assert not set(user.game_id[3:]) & set("0O1I")
    assert user.role == "player" and user.token_version == 0


# ---- Sign in ----------------------------------------------------------------

def test_login_returns_username_and_game_id_only(client, user):
    reply = client.post("/auth/login", json={"email": "ADA@example.com ", "password": PASSWORD})
    assert reply.status_code == 200
    assert reply.json() == {"username": "ada_l", "game_id": user.game_id}


def test_wrong_password_and_unknown_email_identical(client, user):
    wrong = client.post("/auth/login", json={"email": "ada@example.com", "password": "Wrong-Password-99"})
    unknown = client.post("/auth/login", json={"email": "nobody@example.com", "password": "Wrong-Password-99"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"message": "Email or password is wrong.", "code": "bad_credentials"}


def test_both_login_paths_call_verify(monkeypatch, db, user):
    calls = []
    real = accounts.hasher

    class Spy:
        def verify(self, hashed, password):
            calls.append(hashed)
            return real.verify(hashed, password)

        def __getattr__(self, name):
            return getattr(real, name)

    monkeypatch.setattr(accounts, "hasher", Spy())
    for email in ("ada@example.com", "nobody@example.com"):
        with pytest.raises(accounts.AccountError):
            accounts.login(db, email, "Wrong-Password-99")
    assert len(calls) == 2
    assert calls[0] == user.password_hash and calls[1] == accounts.DUMMY_HASH


# ---- Stored hash ------------------------------------------------------------

def test_stored_value_is_argon2_hash_and_password_never_leaks(client, db, caplog):
    caplog.set_level(logging.DEBUG)
    bodies = [client.post("/auth/register", json=register_body()).text,
              client.post("/auth/login", json={"email": "ada@example.com", "password": PASSWORD}).text,
              client.post("/auth/login", json={"email": "ada@example.com", "password": PASSWORD + "x"}).text,
              client.post("/auth/register", json=register_body(again="nope")).text]
    stored = db.scalar(select(User.password_hash))
    assert stored.startswith("$argon2")
    assert stored != PASSWORD and PASSWORD not in stored
    for body in bodies:
        assert PASSWORD not in body and stored not in body and "argon2" not in body
    assert PASSWORD not in caplog.text and stored not in caplog.text


def test_two_users_same_password_get_different_hashes(db):
    first = accounts.register(db, "a@example.com", "user_a", PASSWORD, PASSWORD)
    second = accounts.register(db, "b@example.com", "user_b", PASSWORD, PASSWORD)
    assert first.password_hash != second.password_hash


# ---- Forgot and reset -------------------------------------------------------

def test_forgot_answers_identically_for_known_and_unknown(client, user, sent_mail):
    known = client.post("/auth/forgot", json={"email": "ada@example.com"})
    unknown = client.post("/auth/forgot", json={"email": "nobody@example.com"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json() == {"message": "If that email has an account, a link is on its way."}
    assert len(sent_mail) == 1 and sent_mail[0][0] == "ada@example.com"


def test_reset_link_uses_fragment_and_only_hash_stored(client, db, user, sent_mail):
    client.post("/auth/forgot", json={"email": "ada@example.com"})
    link = sent_mail[0][1]
    assert link.startswith("http://localhost:3100/reset#token=")
    token = token_from(link)
    stored = db.scalars(select(ResetToken.token_hash)).all()
    assert stored == [accounts.digest(token)] and token not in stored


def test_reset_link_works_once_then_fails(client, user, sent_mail):
    client.post("/auth/forgot", json={"email": "ada@example.com"})
    token = token_from(sent_mail[0][1])
    first = client.post("/auth/reset", json={"token": token, "password": OTHER_PASSWORD,
                                             "password_again": OTHER_PASSWORD})
    assert first.status_code == 200
    assert client.post("/auth/login", json={"email": "ada@example.com", "password": OTHER_PASSWORD}).status_code == 200
    assert client.post("/auth/login", json={"email": "ada@example.com", "password": PASSWORD}).status_code == 401
    second = client.post("/auth/reset", json={"token": token, "password": "Third-Strong-Pass-55",
                                              "password_again": "Third-Strong-Pass-55"})
    assert second.status_code == 400 and second.json()["code"] == "bad_token"


def test_expired_reset_link_fails(db, user):
    sent = []
    accounts.request_reset(db, "ada@example.com", send=lambda to, link: sent.append(link))
    row = db.scalars(select(ResetToken)).one()
    row.expires_at = now() - timedelta(seconds=1)
    db.commit()
    with pytest.raises(accounts.AccountError) as caught:
        accounts.reset_password(db, token_from(sent[0]), OTHER_PASSWORD)
    assert caught.value.code == "bad_token"


def test_reset_link_expires_after_30_minutes(db, user):
    accounts.request_reset(db, "ada@example.com", send=lambda to, link: None)
    row = db.scalars(select(ResetToken)).one()
    minutes = (row.expires_at.replace(tzinfo=None) - now().replace(tzinfo=None)).total_seconds() / 60
    assert 29 < minutes <= 30


def test_used_reset_link_fails(db, user):
    sent = []
    accounts.request_reset(db, "ada@example.com", send=lambda to, link: sent.append(link))
    row = db.scalars(select(ResetToken)).one()
    row.used_at = now()
    db.commit()
    with pytest.raises(accounts.AccountError) as caught:
        accounts.reset_password(db, token_from(sent[0]), OTHER_PASSWORD)
    assert caught.value.code == "bad_token"


def test_unknown_reset_token_fails(client):
    reply = client.post("/auth/reset", json={"token": "made-up", "password": OTHER_PASSWORD,
                                             "password_again": OTHER_PASSWORD})
    assert reply.status_code == 400 and reply.json()["code"] == "bad_token"


def test_reset_applies_password_rules(db, user):
    sent = []
    accounts.request_reset(db, "ada@example.com", send=lambda to, link: sent.append(link))
    with pytest.raises(accounts.AccountError) as caught:
        accounts.reset_password(db, token_from(sent[0]), "short")
    assert caught.value.code == "weak_password"
    assert db.scalars(select(ResetToken)).one().used_at is None


def test_token_version_changes_after_reset(db, user):
    sent = []
    db.add(RefreshToken(token_hash="h" * 64, user_id=user.id, family_id="f1", expires_at=now() + timedelta(days=7)))
    db.commit()
    accounts.request_reset(db, "ada@example.com", send=lambda to, link: sent.append(link))
    before = user.token_version
    accounts.reset_password(db, token_from(sent[0]), OTHER_PASSWORD)
    db.refresh(user)
    assert user.token_version == before + 1
    assert db.scalars(select(RefreshToken)).one().revoked_at is not None


# ---- Change and delete ------------------------------------------------------

def test_change_routes_need_a_session(client, user):
    assert client.post("/auth/change-password", json={"current_password": PASSWORD, "new_password": OTHER_PASSWORD,
                                                      "new_password_again": OTHER_PASSWORD}).status_code == 401
    assert client.post("/auth/change-username", json={"current_password": PASSWORD,
                                                      "username": "new_name"}).status_code == 401
    assert client.request("DELETE", "/auth/account", json={"password": PASSWORD}).status_code == 401


def test_change_password_needs_current_password(client, db, user):
    sign_in(client)
    wrong = client.post("/auth/change-password", json={
        "current_password": "Wrong-Password-99", "new_password": OTHER_PASSWORD, "new_password_again": OTHER_PASSWORD})
    assert wrong.status_code == 403 and wrong.json()["code"] == "bad_credentials"
    right = client.post("/auth/change-password", json={
        "current_password": PASSWORD, "new_password": OTHER_PASSWORD, "new_password_again": OTHER_PASSWORD})
    assert right.status_code == 200
    db.refresh(user)
    assert user.token_version == 1
    assert client.get("/api/me").status_code == 200
    assert client.post("/auth/login", json={"email": "ada@example.com", "password": OTHER_PASSWORD}).status_code == 200


def test_change_username_needs_current_password(client, db, user):
    sign_in(client)
    wrong = client.post("/auth/change-username", json={"current_password": "Wrong-Password-99", "username": "new_name"})
    assert wrong.status_code == 403
    right = client.post("/auth/change-username", json={"current_password": PASSWORD, "username": "new_name"})
    assert right.status_code == 200 and right.json() == {"username": "new_name", "game_id": user.game_id}


def test_change_username_to_taken_name_refused(client, db, user):
    accounts.register(db, "b@example.com", "Bob_B", OTHER_PASSWORD, OTHER_PASSWORD)
    sign_in(client)
    reply = client.post("/auth/change-username", json={"current_password": PASSWORD, "username": "bob_b"})
    assert reply.status_code == 409 and reply.json()["code"] == "taken"


def test_delete_needs_current_password_and_cascades(client, db, user):
    accounts.request_reset(db, "ada@example.com", send=lambda to, link: None)
    sign_in(client)
    wrong = client.request("DELETE", "/auth/account", json={"password": "Wrong-Pass-123"})
    assert wrong.status_code == 403
    right = client.request("DELETE", "/auth/account", json={"password": PASSWORD})
    assert right.status_code == 200
    db.expire_all()
    assert db.scalars(select(User)).all() == []
    assert db.scalars(select(ResetToken)).all() == []
    assert db.scalars(select(RefreshToken)).all() == []
    assert client.get("/api/me").status_code == 401


# ---- Error shape ------------------------------------------------------------

def test_validation_error_does_not_echo_password(client):
    reply = client.post("/auth/login", json={"email": "ada@example.com", "password": PASSWORD, "extra": 1}
                        | {"email": ["not", "a", "string"]})
    assert reply.status_code == 422
    assert PASSWORD not in reply.text and set(reply.json()) == {"message", "code"}


def test_private_responses_are_not_cached(client, user):
    reply = client.post("/auth/login", json={"email": "ada@example.com", "password": PASSWORD})
    assert reply.headers["cache-control"] == "no-store"
