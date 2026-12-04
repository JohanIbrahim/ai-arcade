"""arcade.json (brief 10.1) must point at routes the Nuxt server really has, and cover all of them."""
import json
import re

from helpers.services import ROOT

ARCADE = json.loads((ROOT / "arcade.json").read_text(encoding="utf-8"))
API = ROOT / "web" / "server" / "api"
AUTH_ROUTE = (API / "auth" / "[...path].post.ts").read_text(encoding="utf-8")
GAME_PROXY = (ROOT / "gateway" / "proxy.py").read_text(encoding="utf-8")


def route_files():
    return sorted(path.relative_to(API).as_posix() for path in API.rglob("*.ts"))


def route_for(path):
    """Which file under web/server/api serves this /api/... path (or None)."""
    assert path.startswith("/api/")
    rest = path[len("/api/"):]
    if rest == "health":
        return "health.get.ts"
    if rest == "me":
        return "me.get.ts"
    if rest.startswith("auth/"):
        action = rest[len("auth/"):]
        return "auth/[...path].post.ts" if f"'{action}'" in AUTH_ROUTE else None
    if re.fullmatch(r"leaderboard/(mystery|kitchen|quiz)", rest):
        return "leaderboard/[game].get.ts"
    if re.fullmatch(r"games/(mystery|kitchen|quiz)/[A-Za-z0-9_\-/{}]+", rest):
        return "games/[game]/[...path].ts"
    return None


def all_paths():
    paths = [ARCADE["health_path"], ARCADE["register"]["path"], ARCADE["login"]["path"], ARCADE["logout_path"],
             ARCADE["forgot"]["path"], ARCADE["me_path"], ARCADE["refresh_path"], ARCADE["reset"]["path"]]
    for game in ARCADE["games"].values():
        paths += [game[key] for key in ("new", "get", "action", "answer", "leaderboard") if key in game]
    return paths


def test_required_fields():
    for key in ("web_url", "health_path", "register", "login", "logout_path", "forgot", "me_path", "games",
                "internal_urls", "eval_command", "report_command"):
        assert key in ARCADE
    assert ARCADE["web_url"].endswith(":3100")
    assert set(ARCADE["games"]) == {"mystery", "kitchen", "quiz"}
    for game in ARCADE["games"].values():
        assert {"new", "get", "action", "action_body", "id_field", "leaderboard"} <= set(game)
    assert ARCADE["internal_urls"] == [f"http://127.0.0.1:{port}" for port in (8301, 8302, 8303)]
    assert ARCADE["eval_command"] == "python evals/run.py --model fake"
    assert ARCADE["report_command"] == "python report.py --runs 20 --yes"


def test_every_path_has_a_route():
    for path in all_paths():
        assert route_for(path), f"{path} is not served by web/server/api"


def test_every_route_is_listed():
    used = {route_for(path) for path in all_paths()}
    # Account deletion is a DELETE the checker does not need; everything else must be in arcade.json.
    assert set(route_files()) - used == {"auth/[...path].delete.ts", "[...].ts"}


def test_game_paths_are_allowed_by_the_gateway():
    for name, game in ARCADE["games"].items():
        for key in ("new", "get", "action", "answer"):
            if key in game:
                tail = game[key].split(f"/api/games/{name}/", 1)[1].replace("{id}", "{id}")
                assert re.search(rf'"(GET|POST) {re.escape(tail)}"', GAME_PROXY), f"{name} {tail} not allow-listed"
