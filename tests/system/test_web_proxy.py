"""The Nuxt server in front of the real gateway and games: the browser's only door.

Needs `npm run build` in web/ (skipped otherwise). Starts the built server with Node.
"""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import httpx
import pytest

from helpers.services import ROOT, Service, free_port, services_available

WEB = ROOT / "web"
SERVER = WEB / ".output" / "server" / "index.mjs"
PASSWORD = "Correct-Horse-Battery-42"
pytestmark = pytest.mark.skipif(not SERVER.exists() or not shutil.which("node")
                                or not services_available("gateway", "mystery", "kitchen", "quiz"),
                                reason="web build, node or service venvs missing")


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    started, web = [], None
    folder = tmp_path_factory.mktemp("web")
    try:
        gateway_port = free_port()
        gateway_url = f"http://127.0.0.1:{gateway_port}"
        games = {name: Service(name, GATEWAY_URL=gateway_url).start() for name in ("mystery", "kitchen", "quiz")}
        started += games.values()
        gateway = Service("gateway", port=gateway_port, MYSTERY_URL=games["mystery"].url, KITCHEN_URL=games["kitchen"].url,
                          QUIZ_URL=games["quiz"].url, TRUSTED_PROXIES="127.0.0.1,::1",
                          DATABASE_URL=f"sqlite:///{(folder / 'gateway.db').as_posix()}").start()
        started.append(gateway)
        port = free_port()
        env = dict(os.environ, PORT=str(port), HOST="127.0.0.1", NUXT_GATEWAY_URL=gateway.url)
        log = open(folder / "web.out", "w", encoding="utf-8")
        web = subprocess.Popen(["node", str(SERVER)], cwd=WEB, env=env, stdout=log, stderr=subprocess.STDOUT)
        url = f"http://127.0.0.1:{port}"
        for _ in range(100):
            try:
                if httpx.get(url + "/", timeout=2).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.2)
        yield {"url": url, "gateway": gateway, **games}
    finally:
        if web:
            web.terminate()
            web.wait(10)
        for service in started:
            service.stop()


def account(site, name):
    http = httpx.Client(base_url=site["url"], timeout=60)
    made = http.post("/api/auth/register", json={"email": f"{name}@example.com", "username": name,
                                                 "password": PASSWORD, "password_again": PASSWORD})
    assert made.status_code == 201, made.text
    signed = http.post("/api/auth/login", json={"email": f"{name}@example.com", "password": PASSWORD})
    assert signed.status_code == 200
    return http, signed


def test_pages_and_security_headers(site):
    page = httpx.get(site["url"] + "/login")
    assert page.status_code == 200 and "<div id=\"__nuxt\"" in page.text
    assert page.headers["x-frame-options"] == "DENY" and page.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]


def test_health_through_web(site):
    health = httpx.get(site["url"] + "/api/health").json()
    assert health["status"] == "ok" and health["model"] == {"provider": "fake", "practice": True, "games_provider": "fake"}
    assert all(game["available"] for game in health["games"].values())


def test_session_cookies_pass_through_httponly(site):
    http, signed = account(site, "web_cookie")
    cookies = signed.headers.get_list("set-cookie")
    assert len(cookies) == 2 and all("HttpOnly" in cookie for cookie in cookies)
    assert any("Path=/api/auth/refresh" in cookie for cookie in cookies)
    assert signed.json() == {"username": "web_cookie", "game_id": signed.json()["game_id"]}
    assert http.get("/api/me").json()["username"] == "web_cookie"
    refreshed = http.post("/api/auth/refresh")
    assert refreshed.status_code == 200 and len(refreshed.headers.get_list("set-cookie")) == 2
    assert http.post("/api/auth/logout").status_code == 200
    http.cookies.clear()
    assert http.get("/api/me").status_code == 401


def test_signed_out_is_refused_by_the_server(site):
    for method, path in (("GET", "/api/me"), ("POST", "/api/games/mystery/games"), ("GET", "/api/leaderboard/quiz")):
        reply = httpx.request(method, site["url"] + path, json={} if method == "POST" else None)
        assert reply.status_code == 401 and reply.json()["code"] == "unauthorized"


def test_only_known_paths_are_forwarded(site):
    http, _ = account(site, "web_paths")
    assert http.post("/api/auth/internal-results", json={}).status_code == 404
    assert http.delete("/api/auth/logout").status_code == 404
    assert http.get("/api/games/chess/games").status_code == 404
    assert http.get("/api/games/mystery/internal/calls").status_code == 404
    assert http.post("/api/games/mystery/games/x%2F..%2Finternal", json={}).status_code == 404
    assert http.get("/api/leaderboard/secret").status_code == 404
    unknown = http.post("/api/internal/results", json={"points": 100000})
    assert unknown.status_code == 404 and unknown.json()["code"] == "not_found"
    assert http.request("PUT", "/api/games/mystery/games", json={}).status_code in (404, 405)


def test_play_a_mystery_turn_with_streaming(site):
    http, signed = account(site, "web_detective")
    game = http.post("/api/games/mystery/games", json={}).json()
    assert game["status"] == "active" and "solution" not in json.dumps(game)
    with http.stream("POST", f"/api/games/mystery/games/{game['id']}/ask/stream",
                     json={"suspect": "s1", "question": "Where were you at midnight?"},
                     headers={"accept": "text/event-stream"}) as reply:
        assert reply.status_code == 200 and reply.headers["content-type"].startswith("text/event-stream")
        events = [json.loads(line[6:]) for line in reply.iter_lines() if line.startswith("data: ")]
    assert events[0]["type"] == "token" and events[-1]["type"] == "done"
    assert events[-1]["game"]["questions_used"] == 1
    other, _ = account(site, "web_intruder")
    assert other.get(f"/api/games/mystery/games/{game['id']}").status_code == 404


def test_kitchen_and_quiz_and_their_boards(site):
    http, signed = account(site, "web_cook")
    order = http.post("/api/games/kitchen/orders", json={"ingredients": ["rice", "eggs", "spinach"], "allergies": []})
    assert order.status_code == 202
    for _ in range(100):
        state = http.get(f"/api/games/kitchen/orders/{order.json()['id']}").json()
        if state["status"] in ("served", "refused", "failed"):
            break
        time.sleep(0.1)
    assert state["status"] == "served"
    quiz = http.post("/api/games/quiz/games", json={"topic": "Science"}).json()
    for _ in range(5):
        view = http.post(f"/api/games/quiz/games/{quiz['id']}/next", json={}).json()
        if view.get("phase") == "wager":  # the final round opens with a wager (Decision 127)
            http.post(f"/api/games/quiz/games/{quiz['id']}/wager", json={"amount": 0})
            http.post(f"/api/games/quiz/games/{quiz['id']}/next", json={})
        http.post(f"/api/games/quiz/games/{quiz['id']}/answer", json={"choice": 0})
        done = http.post(f"/api/games/quiz/games/{quiz['id']}/finish", json={}).json()
    assert done["status"] == "finished"
    time.sleep(0.5)
    for game in ("kitchen", "quiz"):
        board = http.get(f"/api/leaderboard/{game}").json()
        assert board["me"]["username"] == "web_cook" and "@" not in json.dumps(board)
    assert http.get("/api/leaderboard/mystery").json()["me"] is None


def test_rate_limit_reaches_the_page_with_retry_after(site):
    email = {"email": "nobody-here@example.com", "password": "Wrong-Password-1"}
    replies = [httpx.post(site["url"] + "/api/auth/login", json=email) for _ in range(6)]
    assert [reply.status_code for reply in replies[:5]] == [401] * 5
    limited = replies[5]
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0
    assert limited.json()["retry_after"] > 0 and limited.json()["code"] == "rate_limited"


def test_spoofed_forwarded_for_does_not_dodge_the_limit(site):
    email = {"email": "spoof-target@example.com", "password": "Wrong-Password-1"}
    codes = [httpx.post(site["url"] + "/api/auth/login", json=email,
                        headers={"x-forwarded-for": f"203.0.113.{n}"}).status_code for n in range(6)]
    assert codes[-1] == 429


def test_reset_token_only_read_from_the_fragment():
    login = (WEB / "app" / "pages" / "login.vue").read_text(encoding="utf-8")
    reset = (WEB / "app" / "pages" / "reset.vue").read_text(encoding="utf-8")
    for page in (login, reset):
        assert "window.location.hash" in page and "history.replaceState" in page
        assert "query.token" not in page and "searchParams" not in page
