"""Timed kitchen rounds (Decision 126): theme, server-owned timer, one order per round."""
import fake_model
import main
import rounds as rounds_module
import rules
from conftest import headers

BASKET = {"ingredients": ["chicken breast", "garlic", "lemon"], "allergies": [], "servings": 2}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def fresh(client, monkeypatch):
    clock = Clock()
    monkeypatch.setattr(rounds_module, "clock", clock)
    reply = client.post("/rounds", headers=headers())
    assert reply.status_code == 201
    return reply.json(), clock


def test_round_has_a_curated_theme_and_waits_for_ready(client, monkeypatch):
    view, _ = fresh(client, monkeypatch)
    assert view["theme"] in rules.THEMES and view["status"] == "waiting" and view["seconds_left"] is None
    # Saving a basket before the timer starts is fine (the fridge may open early); nothing is cooked.
    assert client.post(f"/rounds/{view['id']}/submit", headers=headers()).status_code == 409


def test_timer_starts_once_and_reconnect_never_restarts_it(client, monkeypatch):
    view, clock = fresh(client, monkeypatch)
    started = client.post(f"/rounds/{view['id']}/ready", headers=headers()).json()
    assert started["status"] == "selecting" and started["seconds_left"] == rules.SELECT_SECONDS
    clock.now += 20
    again = client.post(f"/rounds/{view['id']}/ready", headers=headers()).json()
    assert again["seconds_left"] == rules.SELECT_SECONDS - 20
    # A refresh asks for a new round: it gets the same open one, with the same deadline.
    reopened = client.post("/rounds", headers=headers()).json()
    assert reopened["id"] == view["id"] and reopened["seconds_left"] == rules.SELECT_SECONDS - 20


def test_basket_is_validated_and_saved_without_model_calls(client, monkeypatch):
    view, _ = fresh(client, monkeypatch)
    client.post(f"/rounds/{view['id']}/ready", headers=headers())
    fake_model.clear_prompts()
    saved = client.post(f"/rounds/{view['id']}/basket", json={"ingredients": ["Rice", "rice", "beans"]},
                        headers=headers()).json()
    assert saved["basket"] == ["rice", "beans"]
    bad = client.post(f"/rounds/{view['id']}/basket", json={"ingredients": ["!!!"]}, headers=headers())
    assert bad.status_code == 400
    assert client.get(f"/rounds/{view['id']}", headers=headers()).json()["basket"] == ["rice", "beans"]
    assert fake_model.PROMPTS == []


def test_early_submit_cooks_once_with_the_theme(client, monkeypatch, reported):
    view, _ = fresh(client, monkeypatch)
    client.post(f"/rounds/{view['id']}/ready", headers=headers())
    client.post(f"/rounds/{view['id']}/basket", json=BASKET, headers=headers())
    fake_model.clear_prompts()
    done = client.post(f"/rounds/{view['id']}/submit", headers=headers()).json()
    twice = client.post(f"/rounds/{view['id']}/submit", headers=headers()).json()
    assert done["status"] == "submitted" and done["submitted_by"] == "player"
    assert twice["order_id"] == done["order_id"] and len(reported) == 1
    order = done["order"]
    assert order["status"] == "served" and order["request"]["theme"] == view["theme"]
    chef = next(prompt for _, step, prompt in fake_model.PROMPTS if step == "chef")
    critic = next(prompt for _, step, prompt in fake_model.PROMPTS if step == "critic")
    assert view["theme"] in chef and "allergies always win" in chef and view["theme"] in critic
    comment = order["served"]["verdict"]["comment"]
    assert "chicken breast" in comment and view["theme"].lower() in comment
    # The true score stays 1-10 and is what the leaderboard gets.
    assert 1 <= order["served"]["verdict"]["score"] <= 10 and reported[0][4] == order["served"]["verdict"]["score"]


def test_expiry_locks_and_submits_exactly_once(client, monkeypatch, reported):
    view, clock = fresh(client, monkeypatch)
    client.post(f"/rounds/{view['id']}/ready", headers=headers())
    client.post(f"/rounds/{view['id']}/basket", json=BASKET, headers=headers())
    clock.now += rules.SELECT_SECONDS + 1
    late = client.post(f"/rounds/{view['id']}/basket", json={"ingredients": ["beef"]}, headers=headers())
    assert late.status_code == 409 and late.json()["code"] == "round_closed"
    first = client.get(f"/rounds/{view['id']}", headers=headers()).json()
    second = client.get(f"/rounds/{view['id']}", headers=headers()).json()
    assert first["submitted_by"] == "timer" and first["order"]["request"]["ingredients"] == BASKET["ingredients"]
    assert first["order_id"] == second["order_id"] and len(reported) == 1


def test_empty_basket_at_expiry_explains_and_allows_a_retry(client, monkeypatch):
    view, clock = fresh(client, monkeypatch)
    client.post(f"/rounds/{view['id']}/ready", headers=headers())
    clock.now += rules.SELECT_SECONDS + 1
    ended = client.get(f"/rounds/{view['id']}", headers=headers()).json()
    assert ended["status"] == "empty" and "empty" in ended["reason"] and ended["order"] is None
    retry = client.post("/rounds", headers=headers()).json()
    assert retry["id"] != view["id"] and retry["status"] == "waiting"


def test_allergy_refusal_still_wins_in_a_round(client, monkeypatch):
    view, _ = fresh(client, monkeypatch)
    client.post(f"/rounds/{view['id']}/ready", headers=headers())
    client.post(f"/rounds/{view['id']}/basket", json={"ingredients": ["rice", "chicken"], "allergies": ["peanut"]},
                headers=headers())
    chef = '{"title": "Satay Rice", "ingredients": ["rice, 300 g", "peanut sauce"], "steps": ["Cook."]}'
    with fake_model.fake_override("kitchen", "chef", chef):
        done = client.post(f"/rounds/{view['id']}/submit", headers=headers()).json()
    assert done["order"]["status"] == "refused" and "peanut" in done["order"]["reason"]


def test_other_player_cannot_touch_the_round(client, monkeypatch):
    view, _ = fresh(client, monkeypatch)
    for path in ("", "/ready", "/submit"):
        method = client.get if not path else client.post
        assert method(f"/rounds/{view['id']}{path}", headers=headers("TQ-OTHER222")).status_code == 404


def test_rounds_survive_a_restart(client, monkeypatch, tmp_path):
    view, clock = fresh(client, monkeypatch)
    client.post(f"/rounds/{view['id']}/ready", headers=headers())
    client.post(f"/rounds/{view['id']}/basket", json=BASKET, headers=headers())
    path = main.get_jobs().path
    main.reset_jobs(path, inline=True)
    clock.now += 5
    again = client.get(f"/rounds/{view['id']}", headers=headers()).json()
    assert again["basket"] == BASKET["ingredients"] and again["seconds_left"] == rules.SELECT_SECONDS - 5


def test_purge_removes_rounds(client, monkeypatch):
    view, _ = fresh(client, monkeypatch)
    reply = client.delete("/internal/players/TQ-COOK2222", headers={"x-internal-secret": headers()["x-internal-secret"]})
    assert reply.json()["removed"] == 1
    assert client.get(f"/rounds/{view['id']}", headers=headers()).status_code == 404
