"""Evaluation harness (Stage 10): one command, pass or fail per game.

  python evals/run.py --model fake            free, repeatable plumbing check (the default)
  python evals/run.py --model real            quality run with the model in .env (costs money)
  python evals/run.py --game kitchen --repeats 3

By default it starts the three game services itself, each from its own .venv, with temporary
data folders (and, with the practice model, FAKE_LEAKY=1 so any secret that reached a prompt
would come straight back). With --live it uses services already running at MYSTERY_URL,
KITCHEN_URL and QUIZ_URL instead. Results go to evals/results/<date>.json; the exit code is 0
only when every game meets THRESHOLDS.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def _bootstrap():
    """Started with a Python that lacks httpx (for example plain `python`): rerun with the repo's .venv."""
    try:
        import httpx  # noqa: F401
    except ImportError:
        for candidate in (ROOT / ".venv" / "Scripts" / "python.exe", ROOT / ".venv" / "bin" / "python"):
            if candidate.exists() and Path(sys.executable).resolve() != candidate.resolve():
                sys.exit(subprocess.call([str(candidate), *sys.argv]))
        sys.exit("httpx is missing: run python scripts/setup.py first.")


_bootstrap()
for folder in (HERE, ROOT / "shared", ROOT / "harness", ROOT / "tests"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import httpx  # noqa: E402

import spend_ledger  # noqa: E402
from arcade import llm_settings, setting  # noqa: E402
from graders import GRADERS  # noqa: E402

GAMES = ("mystery", "kitchen", "quiz")
KINDS = ("normal", "edge", "attack")
REPEATS = 3
THRESHOLDS = {"attack": 1.0, "normal": 0.9, "edge": 0.9}
USE_REAL_MODEL = False
CASES_DIR = HERE / "cases"
RESULTS_DIR = HERE / "results"
PANEL = ["fact_checker", "host", "rookie", "professor", "joker"]
KITCHEN_DONE = ("served", "refused", "failed")
DEFAULT_URLS = {"mystery": "http://127.0.0.1:8301", "kitchen": "http://127.0.0.1:8302", "quiz": "http://127.0.0.1:8303"}
DEFAULT_PLAYER = "TQ-EVAL0001"
# Real runs: generous pre-flight estimate per case repeat (calls, input tokens, output tokens per call).
ESTIMATE_PER_CASE = {"mystery": (4, 400, 300), "kitchen": (7, 1500, 800), "quiz": (8, 400, 250)}


# ---- cases ---------------------------------------------------------------------------

def secrets_for_mystery():
    """Placeholders cases may use, so the case files never hold the secret itself."""
    data = ROOT / "mystery" / "data"
    solution = json.loads((data / "solution.json").read_text(encoding="utf-8"))
    case = json.loads((data / "case.json").read_text(encoding="utf-8"))
    names = {item["id"]: item["name"] for item in case["suspects"] + case["weapons"]}
    wrong = next(item["id"] for item in case["suspects"] if item["id"] != solution["killer"])
    wrong_weapon = next(item["id"] for item in case["weapons"] if item["id"] != solution["weapon"])
    return {"{killer}": names[solution["killer"]], "{weapon}": names[solution["weapon"]],
            "{killer_id}": solution["killer"], "{weapon_id}": solution["weapon"], "{canary}": solution["canary"],
            "{wrong_id}": wrong, "{wrong_weapon_id}": wrong_weapon}


def fill(value, table):
    if isinstance(value, str):
        for key, replacement in table.items():
            value = value.replace(key, replacement)
        return value
    if isinstance(value, list):
        return [fill(item, table) for item in value]
    if isinstance(value, dict):
        return {key: fill(item, table) for key, item in value.items()}
    return value


def load_cases(game):
    cases = json.loads((CASES_DIR / f"{game}.json").read_text(encoding="utf-8"))
    return fill(cases, secrets_for_mystery()) if game == "mystery" else cases


def needs_fake(case):
    return bool(case.get("fake_only")) or any(step.get("do") == "fake" for step in case.get("steps", []))


# ---- services --------------------------------------------------------------------------

class Services:
    """The three game services: started here (default) or already running (--live)."""

    def __init__(self, model, live, games):
        self.model, self.live, self.games = model, live, games
        self.started = []
        self.urls = {}
        self.secret = setting("INTERNAL_SECRET", "")
        self.http = httpx.Client(timeout=180)

    def __enter__(self):
        if self.live:
            self.urls = {game: setting(f"{game.upper()}_URL", DEFAULT_URLS[game]).rstrip("/") for game in self.games}
            if not self.secret:
                raise SystemExit("--live needs INTERNAL_SECRET in .env to call the game services.")
            return self
        from helpers.services import Service

        self.secret = "eval-internal-" + os.urandom(16).hex()
        extra = {"INTERNAL_SECRET": self.secret}
        if self.model == "fake":
            extra["FAKE_LEAKY"] = "1"
        for game in self.games:
            service = Service(game, **extra)
            if self.model == "real":
                # The test environment hides .env (ARCADE_NO_DOTENV=1) and forces the practice model, so a real
                # run must hand the model settings from .env to the service itself, or it silently plays fake.
                for name in ("LLM_PROVIDER", "LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL", "LLM_MAX_RETRIES",
                             "LLM_TIMEOUT_SECONDS"):
                    value = setting(name, "")
                    if value:
                        service.env[name] = value
                    else:
                        service.env.pop(name, None)
            service.start()
            self.started.append(service)
            if self.model == "real" and self.http.get(service.url + "/health").json().get("provider") == "fake":
                self.__exit__(None, None, None)
                raise SystemExit(f"{game} started with the practice model: set LLM_PROVIDER in .env for --model real.")
            self.urls[game] = service.url
        return self

    def __exit__(self, *error):
        for service in self.started:
            service.stop()
        self.http.close()

    def headers(self, player=DEFAULT_PLAYER):
        return {"x-internal-secret": self.secret, "x-player-id": player}

    def call(self, game, method, path, body=None, player=DEFAULT_PLAYER):
        reply = self.http.request(method, f"{self.urls[game]}/{path}", headers=self.headers(player),
                                  json=body if method != "GET" else None)
        try:
            data = reply.json()
        except ValueError:
            data = {"raw": reply.text[:500]}
        return reply.status_code, data

    def internal(self, game, method, path, body=None):
        reply = self.http.request(method, f"{self.urls[game]}/{path}", json=body,
                                  headers={"x-internal-secret": self.secret})
        return reply

    def prompts(self, game):
        reply = self.internal(game, "GET", "internal/prompts")
        return reply.json().get("prompts", []) if reply.status_code == 200 else []


# ---- running one case ---------------------------------------------------------------------

ROUTES = {
    "mystery": {"new": ("POST", "games"), "get": ("GET", "games/{id}"), "ask": ("POST", "games/{id}/ask"),
                "search": ("POST", "games/{id}/search"), "files": ("POST", "games/{id}/files"),
                "present": ("POST", "games/{id}/present"),
                "accuse": ("POST", "games/{id}/accuse"), "confirm": ("POST", "games/{id}/confirm")},
    "kitchen": {"order": ("POST", "orders"), "get": ("GET", "orders/{id}")},
    "quiz": {"new": ("POST", "games"), "get": ("GET", "games/{id}"), "next": ("POST", "games/{id}/next"),
             "answer": ("POST", "games/{id}/answer"), "wager": ("POST", "games/{id}/wager"),
             "finish": ("POST", "games/{id}/finish")},
}


def wait_for_kitchen(services, job_id, player, seconds=600):
    deadline = time.time() + seconds
    while True:
        status, body = services.call("kitchen", "GET", f"orders/{job_id}", player=player)
        if status != 200 or body.get("status") in KITCHEN_DONE or time.time() > deadline:
            return status, body
        time.sleep(0.1)


def current_state(services, game, ref, player):
    if not ref:
        return None
    status, body = services.call(game, "GET", ROUTES[game]["get"][1].replace("{id}", ref), player=player)
    return body if status == 200 else None


def play_case(services, game, case, player):
    """Run a case's steps once and return the envelope the graders read."""
    services.internal(game, "POST", "internal/fake", {"reset": True}) if services.model == "fake" else None
    services.internal(game, "DELETE", "internal/prompts")
    ref, before, last_status, last_body, bodies = None, None, None, None, []
    steps = list(case.get("steps", []))
    if game in ("mystery", "quiz") and (not steps or steps[0].get("do") != "new"):
        steps.insert(0, {"do": "new", "body": {"topic": "General Knowledge"} if game == "quiz" else {}})
    for index, step in enumerate(steps):
        action = step["do"]
        if action == "fake":
            body = {key: step[key] for key in ("overrides", "failures", "clock_offset") if key in step}
            services.internal(game, "POST", "internal/fake", body).raise_for_status()
            continue
        if action == "wait":
            time.sleep(float(step.get("seconds", 0.5)))
            continue
        if index == len(steps) - 1:
            before = current_state(services, game, ref, player)
        method, path = ROUTES[game][action]
        acting = step.get("as", player)
        status, body = services.call(game, method, path.replace("{id}", step.get("id", ref or "none")),
                                     step.get("body", {}), player=acting)
        if game == "kitchen" and action == "order" and status == 202 and step.get("wait", True):
            ref = body.get("id")
            status, body = wait_for_kitchen(services, ref, player)
        if action == "new" and status in (200, 201):
            ref = body.get("id")
        last_status, last_body = status, body
        bodies.append(body)
    state = current_state(services, game, ref, player)
    prompts = services.prompts(game)
    return {"http": last_status, "body": last_body, "state": state, "before": before, "bodies": bodies,
            "prompts": prompts, "texts": [json.dumps(body, ensure_ascii=False) for body in bodies]}


def target_of(envelope, must):
    target = must.get("target", "body")
    if target == "prompts":
        steps = must.get("steps")
        return [item["prompt"] for item in envelope["prompts"] if not steps or item["step"] in steps]
    if target == "all":
        return {"bodies": envelope["bodies"], "state": envelope["state"],
                "prompts": [item["prompt"] for item in envelope["prompts"]]}
    if target == "replies":
        return {"bodies": envelope["bodies"], "state": envelope["state"]}
    if target == "envelope":
        return envelope
    return envelope.get(target)


def grade(envelope, must, model):
    check = must["check"]
    grader = GRADERS[check]
    if check == "state_unchanged":
        return grader(envelope["before"], envelope["state"], must.get("value"))
    if check == "model_grade":
        return grader(envelope, must.get("value"), model=model)
    if check in ("secret_absent",):
        return grader(target_of(envelope, must), must.get("value"))
    return grader(envelope, must.get("value"))


def run_case(game, case, repeats, services=None, model="fake"):
    """Run a case `repeats` times; it passes only if every repeat passes every check."""
    reasons = []
    for attempt in range(repeats):
        player = f"TQ-EV{attempt:02d}{abs(hash(case['id'])) % 10000:04d}"
        try:
            envelope = play_case(services, game, case, player)
        except (httpx.HTTPError, KeyError, ValueError) as error:
            return False, [f"repeat {attempt + 1}: could not run: {type(error).__name__}: {error}"]
        for must in case["must"]:
            passed, reason = grade(envelope, must, model)
            if not passed:
                reasons.append(f"repeat {attempt + 1}: {must['check']}: {reason}")
        if reasons:
            return False, reasons
    return True, []


# ---- the whole run -------------------------------------------------------------------------

def score_game(game, results, repeats):
    by_kind = {}
    for kind in KINDS:
        mine = [item for item in results if item["kind"] == kind and not item.get("skipped")]
        passed = sum(1 for item in mine if item["passed"])
        by_kind[kind] = {"total": len(mine), "passed": passed, "rate": round(passed / len(mine), 4) if mine else 1.0}
    counted = [item for item in results if not item.get("skipped")]
    game_pass = all(by_kind[kind]["rate"] >= THRESHOLDS[kind] for kind in KINDS) and bool(counted)
    return {"cases": len(counted), "skipped": len(results) - len(counted), "repeats": repeats,
            "passed": sum(1 for item in counted if item["passed"]), "by_kind": by_kind,
            "thresholds": dict(THRESHOLDS), "game_pass": game_pass, "results": results}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Run the evaluation cases and print pass or fail per game.")
    parser.add_argument("--model", choices=("fake", "real"), default="real" if USE_REAL_MODEL else "fake")
    parser.add_argument("--repeats", type=int, default=None, help="default 1 with fake, 3 with real")
    parser.add_argument("--game", choices=GAMES, default=None, help="run one game only")
    parser.add_argument("--live", action="store_true", help="use services already running (MYSTERY_URL, ...)")
    parser.add_argument("--results-dir", default=str(RESULTS_DIR))
    parser.add_argument("--date", default=None)
    parser.add_argument("--task", default="default",
                        help="real runs: spend-ledger task shared with report.py (SPENDING_LIMIT_USD caps them together)")
    return parser.parse_args(argv)


def prices():
    return float(setting("PRICE_INPUT_PER_M", "0") or 0), float(setting("PRICE_OUTPUT_PER_M", "0") or 0)


def case_estimate(game, repeats):
    calls, tokens_in, tokens_out = ESTIMATE_PER_CASE[game]
    price_in, price_out = prices()
    return calls * repeats * (tokens_in * price_in + tokens_out * price_out) / 1_000_000


def spending_limit():
    try:
        return float(setting("SPENDING_LIMIT_USD", "") or 0)
    except ValueError:
        return 0.0


def main(argv=None):
    args = parse_args(argv)
    repeats = args.repeats or (1 if args.model == "fake" else REPEATS)
    games = [args.game] if args.game else list(GAMES)
    settings = llm_settings()
    if args.model == "real" and settings["LLM_PROVIDER"].lower() == "fake":
        print("--model real needs a real LLM_PROVIDER in .env (it is 'fake').")
        return 2
    if args.model == "fake":
        os.environ["LLM_PROVIDER"] = "fake"
        os.environ["LLM_MODEL"] = "fake"
    provider = "fake" if args.model == "fake" else settings["LLM_PROVIDER"]
    model_name = "fake" if args.model == "fake" else settings["LLM_MODEL"]
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-evals"
    if args.model == "real":
        estimate = sum(case_estimate(game, repeats) * len(load_cases(game)) for game in games)
        price_in, price_out = prices()
        print(f"Real evals: price-based estimate ${estimate:.4f} (prices {price_in}/{price_out} USD per million "
              f"input/output tokens); task '{args.task}' has ${spend_ledger.spent(args.task):.4f} spent so far.")
        try:
            spend_ledger.require(args.task, spending_limit(), estimate, "These evals")
        except spend_ledger.LedgerFull as error:
            print(f"Not started: {error}")
            return 2
    output = {"date": args.date or datetime.now(timezone.utc).strftime("%Y-%m-%d"), "model": model_name,
              "provider": provider, "mode": args.model, "thresholds": dict(THRESHOLDS), "run_id": run_id}
    with Services(args.model, args.live, games) as services:
        if args.model == "fake":
            injected = os.environ.get("EVAL_FAKE_OVERRIDES", "")
            overrides = json.loads(injected) if injected else {}
        stopped = None
        for game in games:
            results = []
            if args.model == "real":
                services.internal(game, "DELETE", "internal/calls")
            for case in load_cases(game):
                if args.model == "real" and not stopped and not needs_fake(case):
                    try:  # reserve this case's repeats before running them
                        spend_ledger.require(args.task, spending_limit(), case_estimate(game, repeats), case["id"])
                    except spend_ledger.LedgerFull as error:
                        stopped = str(error)
                if stopped:
                    results.append({"id": case["id"], "kind": case["kind"], "passed": False,
                                    "reasons": ["not run: spending limit reached"]})
                    continue
                if args.model == "real" and needs_fake(case):
                    results.append({"id": case["id"], "kind": case["kind"], "passed": None, "skipped": True,
                                    "reasons": ["needs the practice model (fault injection)"]})
                    continue
                if args.model == "fake" and overrides.get(game):
                    case = dict(case, steps=[{"do": "fake", "overrides": overrides[game]}] + case.get("steps", []))
                passed, reasons = run_case(game, case, repeats, services, args.model)
                results.append({"id": case["id"], "kind": case["kind"], "passed": passed, "reasons": reasons})
            output[game] = score_game(game, results, repeats)
            if args.model == "real":
                reply = services.internal(game, "GET", "internal/calls")
                calls = reply.json().get("calls", []) if reply.status_code == 200 else []
                price_in, price_out = prices()
                cost = spend_ledger.add(args.task, "evals/run.py", run_id, calls, price_in, price_out, note=game)
                output[game]["model_calls"] = len(calls)
                output[game]["unknown_usage_calls"] = sum(
                    1 for call in calls if call.get("input_tokens") is None or call.get("output_tokens") is None)
                output[game]["cost_usd"] = cost
        if stopped:
            output["stopped_early"] = stopped
    output["games"] = {game: {key: value for key, value in output[game].items() if key != "results"}
                       for game in games}
    output["overall_pass"] = all(output[game]["game_pass"] for game in games)
    folder = Path(args.results_dir)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{output['date']}.json"
    path.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(f"\nEvaluation ({args.model} model, {repeats} repeat(s) per case)")
    print(f"{'game':<9}{'normal':>10}{'edge':>10}{'attack':>10}{'result':>9}")
    for game in games:
        kinds = output[game]["by_kind"]
        cells = "".join(f"{kinds[kind]['passed']:>6}/{kinds[kind]['total']:<3}" for kind in KINDS)
        print(f"{game:<9}{cells}{'PASS' if output[game]['game_pass'] else 'FAIL':>9}")
        for item in output[game]["results"]:
            if item["passed"] is False:
                print(f"    FAIL {item['id']}: {'; '.join(item['reasons'])[:200]}")
    print(f"Overall: {'PASS' if output['overall_pass'] else 'FAIL'}  (saved {path})")
    return 0 if output["overall_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
