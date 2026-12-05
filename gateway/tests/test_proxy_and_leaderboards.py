import json
import os

import httpx
import pytest
from sqlalchemy import select

import accounts
import proxy
import results
from conftest import OTHER_PASSWORD, PASSWORD, sign_in
from db import User

SECRET = os.environ["INTERNAL_SECRET"]
INTERNAL = {"x-internal-secret": SECRET}


class FakeGames:
    def __init__(self):
        self.calls = []
        self.down = set()
        self.slow = set()
        self.reply = None

    def __call__(self, request):
        game = {8301: "mystery", 8302: "kitchen", 8303: "quiz"}[request.url.port]
        self.calls.append((game, request.method, request.url.path, dict(request.headers),
                           request.content.decode() if request.content else ""))
        if game in self.down:
            raise httpx.ConnectError("refused", request=request)
        if game in self.slow:
            raise httpx.ReadTimeout("slow", request=request)
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok", "game": game})
        if self.reply:
            return self.reply(request)
        if request.url.path.endswith("/ask/stream"):
            return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                  content=b'data: {"type": "token", "text": "Hello"}\n\ndata: {"type": "done"}\n\n')
        return httpx.Response(200, json={"id": "g1", "game": game}, headers={"x-model-tokens": "120",
                                                                              "x-secret-internal": "nope"})


@pytest.fixture(autouse=True)
def fresh_boards():
    results.invalidate()
    yield
    results.invalidate()


@pytest.fixture
def games(monkeypatch):
    fake = FakeGames()
    monkeypatch.setattr(proxy, "TRANSPORT", httpx.MockTransport(fake))
    results.invalidate()
    return fake


def register(db, number):
    return accounts.register(db, f"player{number}@example.com", f"player_{number}", PASSWORD, PASSWORD)


# ---- Proxy ------------------------------------------------------------------------

def test_signed_out_game_call_is_401_before_game(client, games):
    for path in ("/games/mystery/games", "/api/games/quiz/games", "/games/kitchen/orders"):
        assert client.post(path, json={}).status_code == 401
    assert games.calls == []


def test_forward_adds_identity_and_drops_spoofed_headers(client, user, games):
    sign_in(client)
    reply = client.post("/api/games/mystery/games/abc123/ask", json={"suspect": "s1", "question": "Hi"},
                        headers={"x-internal-secret": "client-guess", "x-player-id": "TQ-SOMEONE",
                                 "x-request-id": "req_fromclient1"})
    assert reply.status_code == 200 and reply.json() == {"id": "g1", "game": "mystery"}
    game, method, path, headers, body = games.calls[-1]
    assert (game, method, path) == ("mystery", "POST", "/games/abc123/ask")
    assert headers["x-internal-secret"] == SECRET
    assert headers["x-player-id"] == user.game_id
    assert headers["x-request-id"] == "req_fromclient1"
    assert json.loads(body) == {"suspect": "s1", "question": "Hi"}
    assert "cookie" not in headers and "x-secret-internal" not in reply.headers
    assert reply.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("method,path", [
    ("GET", "/games/mystery/internal/calls"), ("POST", "/games/mystery/secret"),
    ("GET", "/games/mystery/games/../internal/calls"), ("DELETE", "/games/mystery/games/abc"),
    ("GET", "/games/mystery/games"), ("POST", "/games/kitchen/games"), ("GET", "/games/chess/games/1"),
    ("POST", "/games/quiz/games/abc/answer/extra"), ("GET", "/games/quiz/games/a%2e%2e"),
])
def test_unlisted_paths_are_404(client, user, games, method, path):
    sign_in(client)
    reply = client.request(method, path, json={})
    assert reply.status_code in (404, 405)
    assert all(call[2] == "/health" for call in games.calls)


def test_new_immersive_routes_allowed_and_plain_code_ones_skip_the_model_cap():
    assert proxy.allowed("mystery", "games/abc/present", "POST")
    assert proxy.allowed("kitchen", "rounds", "POST") and proxy.allowed("kitchen", "rounds/r1", "GET")
    for action in ("ready", "basket", "submit"):
        assert proxy.allowed("kitchen", f"rounds/r1/{action}", "POST")
    assert proxy.allowed("quiz", "games/g1/wager", "POST")
    assert not proxy.allowed("kitchen", "rounds/r1/basket", "GET")
    assert proxy.is_new_game("rounds", "POST")
    assert not proxy.uses_model("kitchen", "rounds/r1/basket") and not proxy.uses_model("quiz", "games/g1/wager")
    assert proxy.uses_model("kitchen", "rounds/r1/submit") and proxy.uses_model("mystery", "games/g1/present")


def test_allowed_matcher():
    assert proxy.allowed("mystery", "games/abc-123_x/confirm", "POST")
    assert not proxy.allowed("mystery", "games/abc/confirm", "GET")
    assert not proxy.allowed("mystery", "games/../x", "POST")
    assert not proxy.allowed("mystery", "games/abc?x=1/ask", "POST")
    assert not proxy.allowed("kitchen", "orders/abc", "POST")
    assert proxy.allowed("kitchen", "orders/abc", "GET")


def test_one_game_down_does_not_break_the_rest(client, user, games):
    games.down.add("kitchen")
    health = client.get("/api/health").json()
    assert health["status"] == "degraded"
    assert health["games"]["kitchen"]["available"] is False
    assert health["games"]["mystery"]["available"] is True and health["games"]["quiz"]["available"] is True
    assert "8302" not in json.dumps(health) and "127.0.0.1" not in json.dumps(health)
    sign_in(client)
    down = client.post("/games/kitchen/orders", json={"ingredients": ["rice"]})
    assert down.status_code == 503 and down.json()["code"] == "game_unavailable"
    assert "127.0.0.1" not in down.text
    assert client.post("/games/quiz/games", json={"topic": "Science"}).status_code == 200


def test_slow_game_times_out_cleanly(client, user, games):
    games.slow.add("quiz")
    sign_in(client)
    reply = client.post("/games/quiz/games", json={"topic": "Science"})
    assert reply.status_code == 504 and reply.json()["code"] == "game_timeout"


def test_game_errors_keep_shape_and_hide_details(client, user, games):
    sign_in(client)
    games.reply = lambda request: httpx.Response(500, text="Traceback (most recent call last): secret path")
    reply = client.post("/games/mystery/games", json={})
    assert reply.status_code == 502 and reply.json() == {"message": "The game had a problem. Try again.",
                                                         "code": "game_error"}
    games.reply = lambda request: httpx.Response(409, json={"message": "Case closed.", "code": "game_over",
                                                           "debug": "x"})
    reply = client.post("/games/mystery/games/abc/ask", json={"suspect": "s1", "question": "Hi"})
    assert reply.status_code == 409 and reply.json() == {"message": "Case closed.", "code": "game_over"}


def test_streaming_is_proxied(client, user, games):
    sign_in(client)
    with client.stream("POST", "/games/mystery/games/abc/ask/stream",
                       json={"suspect": "s1", "question": "Hi"}) as reply:
        assert reply.headers["content-type"].startswith("text/event-stream")
        text = "".join(reply.iter_text())
    assert '"Hello"' in text and '"done"' in text


def test_new_game_and_action_limits(client, user, games, monkeypatch):
    import config

    monkeypatch.setitem(config.LIMITS, "new_game", (2, 3600))
    monkeypatch.setitem(config.LIMITS, "action", (3, 60))
    sign_in(client)
    created = [client.post("/games/quiz/games", json={"topic": "Science"}).status_code for _ in range(3)]
    assert created == [200, 200, 429]
    actions = [client.post("/games/quiz/games/g1/next", json={}).status_code for _ in range(4)]
    assert actions == [200, 200, 200, 429]


def test_model_tokens_count_toward_daily_budget(client, user, games, monkeypatch):
    import config
    import limits

    monkeypatch.setattr(config, "DAILY_MODEL_TOKENS", 200)
    sign_in(client)
    assert client.post("/games/quiz/games/g1/next", json={}).status_code == 200
    assert client.post("/games/quiz/games/g1/next", json={}).status_code == 200
    blocked = client.post("/games/quiz/games/g1/next", json={})
    assert blocked.status_code == 429 and blocked.json()["code"] == "budget_exhausted"


# ---- Results ------------------------------------------------------------------------

def push(client, player, ref, game="mystery", outcome="won", points=100, effort=4, headers=INTERNAL):
    return client.post("/internal/results", json={"game": game, "player_id": player, "game_ref": ref,
                                                  "outcome": outcome, "points": points, "effort": effort},
                       headers=headers)


def test_internal_results_need_the_secret(client, user):
    assert push(client, user.game_id, "r1", headers={}).status_code == 403
    assert push(client, user.game_id, "r1", headers={"x-internal-secret": "wrong"}).status_code == 403
    sign_in(client)
    assert push(client, user.game_id, "r1", headers={}).status_code == 403


def test_internal_results_idempotent(client, db, user):
    first = push(client, user.game_id, "ref-1")
    again = push(client, user.game_id, "ref-1")
    assert first.json() == {"recorded": True, "created": True}
    assert again.json() == {"recorded": True, "created": False}
    assert len(db.scalars(select(results.Result)).all()) == 1


def test_internal_results_validate(client, user):
    assert push(client, user.game_id, "x", game="chess").status_code == 400
    assert push(client, user.game_id, "x", outcome="cheated").status_code == 400
    assert push(client, "TQ-NOBODY99", "x").status_code == 400


@pytest.mark.parametrize("game,outcome,points,effort", [
    ("mystery", "won", 99, 3), ("mystery", "lost", 100, 3), ("mystery", "won", 100, 13),
    ("kitchen", "served", 11, 0), ("kitchen", "served", 0, 0), ("kitchen", "refused", 5, 0),
    ("kitchen", "served", 8, 3), ("quiz", "finished", 81, 5), ("quiz", "finished", 40, 6)])
def test_impossible_results_refused(client, user, game, outcome, points, effort):
    reply = push(client, user.game_id, "bad", game, outcome, points, effort)
    assert reply.status_code == 400 and reply.json()["code"] == "bad_result"
    assert push(client, user.game_id, "good", "quiz", "finished", 80, 5).status_code == 200


def test_three_separate_boards(client, db, user):
    bob = register(db, 2)
    push(client, user.game_id, "m1", "mystery", "won", 100, 5)
    push(client, bob.game_id, "m2", "mystery", "lost", 0, 12)
    push(client, bob.game_id, "k1", "kitchen", "served", 8, 1)
    push(client, user.game_id, "q1", "quiz", "finished", 30, 5)
    sign_in(client)
    boards = {game: client.get(f"/api/leaderboard/{game}").json() for game in results.GAMES}
    assert [row["username"] for row in boards["mystery"]["top"]] == ["ada_l", "player_2"]
    assert [row["username"] for row in boards["kitchen"]["top"]] == ["player_2"]
    assert [row["username"] for row in boards["quiz"]["top"]] == ["ada_l"]
    assert boards["kitchen"]["me"] is None and boards["mystery"]["me"]["rank"] == 1
    for board in boards.values():
        text = json.dumps(board)
        assert "@example.com" not in text and "user_id" not in text and "password" not in text
        for row in board["top"]:
            assert set(row) == {"rank", "username", "game_id", "score", "games_played", "effort"}


def test_ranking_rules(client, db, user):
    players = [register(db, n) for n in range(2, 5)]
    push(client, players[0].game_id, "a", "mystery", "won", 100, 9)
    push(client, players[1].game_id, "b", "mystery", "won", 100, 4)
    push(client, players[2].game_id, "c", "mystery", "lost", 0, 1)
    push(client, players[0].game_id, "k1", "kitchen", "served", 8, 2)
    push(client, players[1].game_id, "k2", "kitchen", "served", 8, 0)
    push(client, players[2].game_id, "k3", "kitchen", "refused", 0, 0)
    push(client, players[0].game_id, "q1", "quiz", "finished", 30, 5)
    push(client, players[1].game_id, "q2", "quiz", "finished", 20, 5)
    push(client, players[1].game_id, "q3", "quiz", "finished", 10, 5)
    sign_in(client)
    names = lambda game: [row["username"] for row in client.get(f"/leaderboard/{game}").json()["top"]]
    assert names("mystery") == ["player_3", "player_2", "player_4"]
    assert names("kitchen") == ["player_3", "player_2", "player_4"]
    assert names("quiz") == ["player_3", "player_2"]


def test_own_rank_shown_outside_top_ten(client, db, user):
    for number in range(2, 14):
        player = register(db, number)
        push(client, player.game_id, f"q{number}", "quiz", "finished", 50 + number, 5)
    push(client, user.game_id, "mine", "quiz", "finished", 1, 5)
    sign_in(client)
    board = client.get("/leaderboard/quiz").json()
    assert len(board["top"]) == 10
    assert board["me"]["rank"] == 13 and board["me"]["username"] == "ada_l"


def test_board_needs_sign_in_and_unknown_game_404(client, user):
    assert client.get("/leaderboard/quiz").status_code == 401
    sign_in(client)
    assert client.get("/leaderboard/chess").status_code == 404


def test_board_cache_refreshes_on_new_result(client, db, user):
    sign_in(client)
    assert client.get("/leaderboard/quiz").json()["top"] == []
    push(client, user.game_id, "q1", "quiz", "finished", 10, 1)
    assert client.get("/leaderboard/quiz").json()["top"][0]["score"] == 10


def test_page_cannot_post_a_score(client, user, games):
    sign_in(client)
    assert client.post("/api/internal/results", json={}).status_code in (404, 405)
    assert client.post("/games/quiz/internal/results", json={}).status_code == 404
    assert client.post("/leaderboard/quiz", json={"score": 999}).status_code == 405


def test_deleting_account_removes_from_every_board(client, db, user, games):
    push(client, user.game_id, "m1", "mystery", "won", 100, 3)
    push(client, user.game_id, "k1", "kitchen", "served", 9, 0)
    push(client, user.game_id, "q1", "quiz", "finished", 40, 5)
    game_id = user.game_id
    register(db, 2)
    sign_in(client)
    assert client.get("/leaderboard/quiz").json()["top"]
    assert client.request("DELETE", "/auth/account", json={"password": PASSWORD}).status_code == 200
    db.expire_all()
    assert db.scalars(select(results.Result)).all() == []
    purged = [call for call in games.calls if call[1] == "DELETE"]
    assert {call[0] for call in purged} == {"mystery", "kitchen", "quiz"}
    assert all(call[2] == f"/internal/players/{game_id}" for call in purged)
    sign_in(client, "player2@example.com", PASSWORD)
    for game in results.GAMES:
        assert client.get(f"/leaderboard/{game}").json()["top"] == []
