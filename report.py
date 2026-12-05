"""Cost and latency report (Stage 9).

Plays every game with a fixed script, RUNS_PER_GAME counted times after WARMUP_RUNS warm-up
runs, reads the model calls each game service recorded, and writes:
  reports/cost_report_<date>.csv   one row per model call (warm-up excluded)
  reports/summary.json             the numbers, all recomputable from the CSV
  reports/cost_report_<date>.md    the readable report

Every run is also kept, never overwritten, in reports/runs/<run_id>/ with a meta.json sidecar (UTC times,
git revision, dependency versions, a settings fingerprint without secrets, the services' effective
provider and model, calls with unknown usage). --select <run_id> rebuilds the final files in reports/ from
a stored run without calling any model (add --baseline-run <run_id> for the before/after table).
Token counts are the provider's own usage; a call without returned usage is left blank (unknown), never
estimated. Spending is checked against SPENDING_LIMIT_USD as one ceiling for the whole --task
(harness/spend_ledger.py), across report runs and evals.

Usage:  python report.py --runs 20 --yes --task my-task --label baseline
LLM_PROVIDER=fake (the default) costs nothing. A real provider is only used when .env says so.
"""
import argparse
import csv
import json
import hashlib
import math
import platform
import secrets
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for folder in ("shared", "harness"):
    if str(ROOT / folder) not in sys.path:
        sys.path.insert(0, str(ROOT / folder))

import httpx  # noqa: E402

import spend_ledger  # noqa: E402
from arcade import llm_settings, setting  # noqa: E402

RUNS_PER_GAME = 20
WARMUP_RUNS = 1
GAMES = ("mystery", "kitchen", "quiz")
CSV_COLUMNS = ["game", "run", "step", "started_at", "ended_at", "latency_s", "input_tokens", "output_tokens",
               "cost_usd", "outcome", "retries", "model"]
SUMMARY_KEYS = ["runs", "calls_avg", "calls_max", "latency_call_avg", "latency_call_p50", "latency_call_p95",
                "latency_action_p50", "latency_action_p95", "latency_game_avg", "latency_game_p95", "tokens_in_avg",
                "tokens_out_avg", "cost_game_avg", "cost_game_max", "error_rate", "retry_rate"]
KITCHEN_INGREDIENTS = ["chicken breast", "garlic", "olive oil", "lemon", "rosemary"]
SCENARIOS = {
    "mystery": [
        ("POST", "games", {}),
        ("POST", "games/{id}/ask", {"suspect": "s1", "question": "Where were you at midnight?"}),
        ("POST", "games/{id}/ask", {"suspect": "s2", "question": "Why were you near the study?"}),
        ("POST", "games/{id}/ask", {"suspect": "s3", "question": "Who did you see in the hall?"}),
        ("POST", "games/{id}/search", {"room": "r1"}),
        ("POST", "games/{id}/files", {"query": "weapon ledger"}),
        ("POST", "games/{id}/accuse", {"suspect": "s1", "weapon": "w1"}),
        ("POST", "games/{id}/confirm", {"confirmed": True}),
    ],
    "kitchen": [
        ("POST", "orders", {"ingredients": KITCHEN_INGREDIENTS, "allergies": [], "servings": 2}),
        ("WAIT", "orders/{id}", None),
    ],
    "quiz": [("POST", "games", {"topic": "World History"})] + [
        step for _ in range(4) for step in (("POST", "games/{id}/next", {}),
                                            ("POST", "games/{id}/answer", {"choice": 0}),
                                            ("POST", "games/{id}/finish", {}))
    ] + [
        # The final round is a wager round (Decision 127): the first "next" opens the wager phase (no model
        # call), the wager locks at once, the second "next" writes the question. Still 30 model calls a game.
        ("POST", "games/{id}/next", {}), ("POST", "games/{id}/wager", {"amount": 0}),
        ("POST", "games/{id}/next", {}), ("POST", "games/{id}/answer", {"choice": 0}),
        ("POST", "games/{id}/finish", {}),
    ],
}
EXPECTED_CALLS = {"mystery": 5, "kitchen": 3, "quiz": 30}
EXPECTED_NOTE = {"kitchen": "3 when the first dish passes, up to 7 with two redos"}
KITCHEN_DONE = ("served", "refused", "failed")
# Pre-flight estimate only (about 2-3x the measured averages per call, 2026-12-04 baseline): input, output.
ESTIMATE_TOKENS_PER_CALL = {"mystery": (400, 300), "kitchen": (1500, 800), "quiz": (400, 250)}
PACKAGES = {"mystery": ("langchain", "langchain-core", "langgraph", "langchain-openai",
                        "langchain-google-genai"),
            "kitchen": ("crewai", "litellm", "openai"),
            "quiz": ("google-adk", "google-genai", "litellm", "openai")}
POLL_SECONDS = 0.25
GAME_TIMEOUT_SECONDS = 600


class RunFailed(RuntimeError):
    pass


# ---- numbers ----------------------------------------------------------------------

def percentile(values, share):
    """Nearest-rank percentile: sort, take the value at rank ceil(share * n). Empty list gives 0.0."""
    ordered = sorted(float(value) for value in values)
    if not ordered:
        return 0.0
    rank = max(1, math.ceil(share * len(ordered)))
    return ordered[min(rank, len(ordered)) - 1]


def prices():
    return float(setting("PRICE_INPUT_PER_M", "0") or 0), float(setting("PRICE_OUTPUT_PER_M", "0") or 0)


def tokens(value):
    """An integer token count, or None when it is unknown (missing or a blank CSV cell)."""
    return None if value is None or value == "" else int(value)


def cost(call):
    """Cost from the provider's own usage; None when the usage is unknown."""
    tokens_in, tokens_out = tokens(call.get("input_tokens")), tokens(call.get("output_tokens"))
    if tokens_in is None or tokens_out is None:
        return None
    price_in, price_out = prices()
    return (tokens_in * price_in + tokens_out * price_out) / 1_000_000


def known(value):
    return float(value) if value not in (None, "") else 0.0


def spending_limit():
    value = setting("SPENDING_LIMIT_USD", "")
    try:
        return float(value) if value else 0.0
    except ValueError:
        return 0.0


def iso(seconds):
    return datetime.fromtimestamp(float(seconds), timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse_iso(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()


def to_row(game, run, call):
    started, ended = float(call["started"]), float(call["ended"])
    return {
        "game": game, "run": int(run), "step": call.get("step", ""),
        "started_at": iso(started), "ended_at": iso(ended), "latency_s": round(ended - started, 6),
        "input_tokens": "" if tokens(call.get("input_tokens")) is None else int(call["input_tokens"]),
        "output_tokens": "" if tokens(call.get("output_tokens")) is None else int(call["output_tokens"]),
        "cost_usd": "" if cost(call) is None else round(cost(call), 10), "outcome": call.get("outcome") or "ok",
        "retries": int(call.get("retries") or 0), "model": call.get("model") or "",
    }


def mean(values):
    values = list(values)
    return statistics.fmean(values) if values else 0.0


def summarise(game, calls, action_latencies, game_latencies=None):
    """The brief's table for one game. calls are CSV rows (counted runs only).

    Whole-game latency is taken from the rows (first call start to last call end in each run)
    so a checker can recompute it from the CSV; game_latencies (wall clock) are kept separately.
    """
    by_run = {}
    for row in calls:
        by_run.setdefault(int(row["run"]), []).append(row)
    runs = sorted(by_run)
    per_run_calls = [len(by_run[run]) for run in runs]
    # Unknown usage (blank cells) adds nothing here; meta.json counts those calls (unknown_usage_calls).
    per_run_cost = [sum(known(row["cost_usd"]) for row in by_run[run]) for run in runs]
    per_run_in = [sum(tokens(row["input_tokens"]) or 0 for row in by_run[run]) for run in runs]
    per_run_out = [sum(tokens(row["output_tokens"]) or 0 for row in by_run[run]) for run in runs]
    per_run_span = [max(parse_iso(row["ended_at"]) for row in by_run[run]) -
                    min(parse_iso(row["started_at"]) for row in by_run[run]) for run in runs]
    latencies = [float(row["latency_s"]) for row in calls]
    total = len(calls)
    summary = {
        "runs": len(runs),
        "calls_avg": round(mean(per_run_calls), 6),
        "calls_max": max(per_run_calls, default=0),
        "latency_call_avg": round(mean(latencies), 6),
        "latency_call_p50": round(percentile(latencies, 0.50), 6),
        "latency_call_p95": round(percentile(latencies, 0.95), 6),
        "latency_action_p50": round(percentile(action_latencies, 0.50), 6),
        "latency_action_p95": round(percentile(action_latencies, 0.95), 6),
        "latency_game_avg": round(mean(per_run_span), 6),
        "latency_game_p95": round(percentile(per_run_span, 0.95), 6),
        "tokens_in_avg": round(mean(per_run_in), 6),
        "tokens_out_avg": round(mean(per_run_out), 6),
        "cost_game_avg": round(mean(per_run_cost), 10),
        "cost_game_max": round(max(per_run_cost, default=0.0), 10),
        "error_rate": round(sum(1 for row in calls if row["outcome"] != "ok") / total, 6) if total else 0.0,
        "retry_rate": round(sum(1 for row in calls if int(row["retries"]) > 0) / total, 6) if total else 0.0,
    }
    if game_latencies:
        summary["latency_game_wall_avg"] = round(mean(game_latencies), 6)
        summary["latency_game_wall_p95"] = round(percentile(game_latencies, 0.95), 6)
    return summary


# ---- playing --------------------------------------------------------------------

class Player:
    """Plays as one player: through the gateway (cookies) or straight to the games (internal secret)."""

    def __init__(self, base_url, via="direct", timeout=120):
        self.base_url = base_url.rstrip("/")
        self.via = via
        self.http = httpx.Client(timeout=timeout)
        self.password = None
        self.game_id = None
        self.signed_in = False

    def service_url(self, game):
        defaults = {"mystery": "http://127.0.0.1:8301", "kitchen": "http://127.0.0.1:8302",
                    "quiz": "http://127.0.0.1:8303"}
        return setting(f"{game.upper()}_URL", defaults[game]).rstrip("/")

    def internal(self, extra=None):
        headers = {"x-internal-secret": setting("INTERNAL_SECRET")}
        headers.update(extra or {})
        return headers

    def sign_up(self):
        tag = secrets.token_hex(4)
        self.password = "Bench-" + secrets.token_urlsafe(18) + "-9a"
        email = f"benchmark-{tag}@example.com"
        try:
            made = self.http.post(f"{self.base_url}/auth/register", json={
                "email": email, "username": f"bench_{tag}", "password": self.password,
                "password_again": self.password})
            if made.status_code != 201:
                raise RunFailed(f"register returned {made.status_code}")
            signed = self.http.post(f"{self.base_url}/auth/login", json={"email": email, "password": self.password})
            if signed.status_code != 200:
                raise RunFailed(f"login returned {signed.status_code}")
            self.game_id = signed.json()["game_id"]
            self.signed_in = True
        except (httpx.HTTPError, RunFailed) as error:
            if self.via == "gateway":
                raise RunFailed(f"cannot sign up through the gateway: {error}") from error
            self.game_id = "TQ-B" + secrets.token_hex(4).upper()[:7]
            print(f"  gateway not reachable ({error}); playing as {self.game_id} without an account.")
        return self.game_id

    def clean_up(self):
        if self.signed_in:
            try:
                self.http.request("DELETE", f"{self.base_url}/auth/account", json={"password": self.password})
            except httpx.HTTPError:
                print("  could not delete the benchmark account; delete it by hand.")
        else:
            for game in GAMES:
                try:
                    self.http.delete(f"{self.service_url(game)}/internal/players/{self.game_id}",
                                     headers=self.internal())
                except httpx.HTTPError:
                    pass
        self.http.close()

    def send(self, game, method, path, body, run):
        headers = {"x-run-number": str(run)}
        if self.via == "gateway":
            url = f"{self.base_url}/api/games/{game}/{path}"
        else:
            url = f"{self.service_url(game)}/{path}"
            headers = self.internal({"x-player-id": self.game_id, **headers})
        reply = self.http.request(method, url, json=body if method != "GET" else None, headers=headers)
        if reply.status_code >= 400:
            try:
                code = reply.json().get("code")
            except ValueError:
                code = "error"
            raise RunFailed(f"{game} {method} {path}: {reply.status_code} {code}")
        return reply.json()

    def clear_calls(self):
        for game in GAMES:
            self.http.delete(f"{self.service_url(game)}/internal/calls", headers=self.internal()).raise_for_status()

    def calls(self, game, run):
        reply = self.http.get(f"{self.service_url(game)}/internal/calls", params={"run": str(run)},
                              headers=self.internal())
        reply.raise_for_status()
        return reply.json()["calls"]


def play_one(game, scenario, player, run):
    """Play one scripted game. Returns (per-action latencies, whole-game seconds, error or None)."""
    actions, game_ref = [], None
    started = time.perf_counter()
    try:
        for method, path, body in scenario:
            path = path.replace("{id}", game_ref or "")
            clicked = time.perf_counter()
            if method == "WAIT":
                deadline = time.time() + GAME_TIMEOUT_SECONDS
                while True:
                    state = player.send(game, "GET", path, None, run)
                    if state.get("status") in KITCHEN_DONE:
                        break
                    if time.time() > deadline:
                        raise RunFailed("kitchen job did not finish in time")
                    time.sleep(POLL_SECONDS)
                actions[-1] += time.perf_counter() - clicked
                if state["status"] == "failed":
                    raise RunFailed("kitchen job failed")
                continue
            reply = player.send(game, method, path, body, run)
            actions.append(time.perf_counter() - clicked)
            game_ref = game_ref or reply.get("id")
    except (RunFailed, httpx.HTTPError) as error:
        return actions, time.perf_counter() - started, str(error)
    return actions, time.perf_counter() - started, None


# ---- writing ------------------------------------------------------------------------

def top_step(rows):
    totals = {}
    for row in rows:
        key = (row["game"], row["step"])
        totals[key] = totals.get(key, 0.0) + known(row["cost_usd"])
    everything = sum(totals.values())
    if not totals:
        return None
    (game, step), spent = max(totals.items(), key=lambda item: item[1])
    used = {}
    for row in rows:
        key = (row["game"], row["step"])
        used[key] = used.get(key, 0) + (tokens(row["input_tokens"]) or 0) + (tokens(row["output_tokens"]) or 0)
    if everything == 0:
        (game, step), _ = max(used.items(), key=lambda item: item[1])
        spent = 0.0
    return {"game": game, "step": step, "cost_usd": round(spent, 10),
            "share": round(spent / everything, 6) if everything else 0.0,
            "tokens": used[(game, step)], "token_share": round(used[(game, step)] / max(1, sum(used.values())), 6)}


def money(value):
    return f"${value:,.4f}" if value < 1 else f"${value:,.2f}"


def markdown(meta, summaries, rows, baseline=None):
    lines = [f"# Cost and latency report, {meta['date']}", "",
             f"Provider `{meta['provider']}`, model `{meta['model']}`. Prices per million tokens: input "
             f"${meta['price_input_per_m']}, output ${meta['price_output_per_m']}. "
             f"{meta['runs_per_game']} counted runs per game after {meta['warmup_runs']} warm-up run(s) "
             "(not counted). Percentiles use the nearest-rank method.", ""]
    if meta.get("stopped_early"):
        lines += [f"**Stopped early:** the spending limit of ${meta['spending_limit_usd']} was reached.", ""]
    unknown = sum((meta.get("unknown_usage_calls") or {}).values())
    if unknown:
        lines += [f"**Usage unknown for {unknown} call(s):** the provider returned no token counts, so their "
                  "token and cost cells are blank and they add nothing to the totals below.", ""]
    if meta.get("run_id"):
        lines += [f"Run `{meta['run_id']}` (all files and the meta.json sidecar: `reports/runs/{meta['run_id']}/`).", ""]
    if meta["provider"] == "fake":
        lines += ["> This run used the practice model (`LLM_PROVIDER=fake`): it checks the plumbing only. "
                  "Latency and cost are not real. Run again with the real model for the hand-in.", ""]
    header = ("| Measure | Value |", "|---|---|")
    for game in GAMES:
        s = summaries[game]
        lines += [f"## {game}", "", *header,
                  f"| Runs counted | {s['runs']} |",
                  f"| Model calls per game | average {s['calls_avg']:.2f}, maximum {s['calls_max']} |",
                  f"| Latency per call (s) | average {s['latency_call_avg']:.3f}, p50 {s['latency_call_p50']:.3f}, "
                  f"p95 {s['latency_call_p95']:.3f} |",
                  f"| Latency per player action (s) | p50 {s['latency_action_p50']:.3f}, "
                  f"p95 {s['latency_action_p95']:.3f} |",
                  f"| Latency per whole game (s) | average {s['latency_game_avg']:.3f}, p95 {s['latency_game_p95']:.3f} |",
                  f"| Tokens per game | input {s['tokens_in_avg']:.0f}, output {s['tokens_out_avg']:.0f} (average) |",
                  f"| Cost per game | average {money(s['cost_game_avg'])}, most expensive run {money(s['cost_game_max'])} |",
                  f"| Error and retry rate | errors {s['error_rate'] * 100:.1f}% of calls, retries "
                  f"{s['retry_rate'] * 100:.1f}% of calls |", ""]
    arcade = meta["arcade"]
    lines += ["## Whole arcade", "", *header,
              f"| Model calls per game (all games) | average {arcade['calls_avg']:.2f} |",
              f"| Cost per game (all games) | average {money(arcade['cost_game_avg'])} |",
              f"| Estimated cost per 100 games | {money(arcade['cost_per_100_games'])} |",
              f"| Estimated cost per 1,000 games | {money(arcade['cost_per_1000_games'])} |",
              f"| Error rate | {arcade['error_rate'] * 100:.1f}% of calls |", "",
              "## What this means", "",
              f"If players finish 1,000 games, spread evenly over the three games, the model bill would be about "
              f"{money(arcade['cost_per_1000_games'])} (about {money(arcade['cost_per_100_games'])} per 100 games). "
              "Mystery costs " + money(summaries['mystery']['cost_game_avg']) + ", Fridge Wars "
              + money(summaries['kitchen']['cost_game_avg']) + " and Quiz Showdown "
              + money(summaries['quiz']['cost_game_avg']) + " per game on average.", ""]
    step = meta.get("top_step")
    if step:
        if step["cost_usd"]:
            lines += [f"The step that costs the most is `{step['step']}` in {step['game']}: "
                      f"{step['share'] * 100:.0f}% of all money spent in this report.", ""]
        else:
            lines += [f"The step that uses the most tokens is `{step['step']}` in {step['game']}: "
                      f"{step['token_share'] * 100:.0f}% of all tokens in this report.", ""]
    lines += ["## One change to cut cost or latency", ""]
    if baseline:
        lines += ["Compared with the earlier run in `" + baseline["file"] + "`:", "",
                  "| Game | Measure | Before | After |", "|---|---|---|---|"]
        for game in GAMES:
            before = baseline["summary"].get(game) or baseline["summary"].get("games", {}).get(game, {})
            for key in ("calls_avg", "latency_game_avg", "cost_game_avg"):
                if key in before:
                    lines.append(f"| {game} | {key} | {before[key]} | {summaries[game][key]} |")
        lines += ["", meta.get("change_note") or "[STUDENT TO FILL] Name the change you made between the two runs "
                  "and say in one sentence whether it was worth it.", ""]
    else:
        lines += ["[STUDENT TO FILL] Pick one change (a cheaper model for a simple step such as the quiz host or "
                  "the mystery narrator, a shorter prompt, parallel calls, or caching), make it, run "
                  "`python report.py --runs 20 --yes --baseline reports/summary.json` again (copy the old "
                  "summary first) and the table of before and after appears here.", ""]
    lines += ["## Files", "", f"- `cost_report_{meta['date']}.csv`: one row per model call, warm-up excluded.",
              "- `summary.json`: these numbers; every one can be recomputed from the CSV "
              "(whole-game latency = first call start to last call end in each run).", ""]
    return "\n".join(lines)


def write_report(rows, summaries, meta, folder, baseline=None, stem=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    date = meta["date"]
    stem = stem or f"cost_report_{date}"
    csv_path = folder / f"{stem}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    summary = {key: meta[key] for key in ("price_input_per_m", "price_output_per_m", "provider", "model", "date",
                                         "percentile_method", "runs_per_game", "warmup_runs", "stopped_early")}
    summary["games"] = {game: summaries[game] for game in GAMES}
    for game in GAMES:
        summary[game] = summaries[game]
    summary["arcade"] = meta["arcade"]
    summary["top_step"] = meta.get("top_step")
    summary_path = folder / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    md_path = folder / f"{stem}.md"
    md_path.write_text(markdown(meta, summaries, rows, baseline), encoding="utf-8")
    return csv_path, summary_path, md_path


def arcade_totals(summaries, rows):
    average = mean(summaries[game]["cost_game_avg"] for game in GAMES)
    return {
        "calls_avg": round(mean(summaries[game]["calls_avg"] for game in GAMES), 6),
        "cost_game_avg": round(average, 10),
        "cost_per_100_games": round(average * 100, 8),
        "cost_per_1000_games": round(average * 1000, 8),
        "error_rate": round(sum(1 for row in rows if row["outcome"] != "ok") / len(rows), 6) if rows else 0.0,
    }


# ---- run records -------------------------------------------------------------------

def new_run_id(label):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in (label or "run"))[:40]
    return f"{stamp}-{safe}"


def git_revision():
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                              timeout=20).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                               capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return {"commit": None, "dirty": None}
    return {"commit": head or None, "dirty": bool(dirty)}


def dependency_versions():
    """Framework versions from each game's own virtualenv (names and versions only)."""
    found = {}
    for game, names in PACKAGES.items():
        python = next((path for path in (ROOT / game / ".venv" / "Scripts" / "python.exe",
                                         ROOT / game / ".venv" / "bin" / "python") if path.exists()), None)
        if python is None:
            found[game] = None
            continue
        code = ("import json,sys\nfrom importlib import metadata\nout={}\nfor n in sys.argv[1:]:\n"
                "    try: out[n]=metadata.version(n)\n    except metadata.PackageNotFoundError: out[n]=None\n"
                "out['python']=sys.version.split()[0]\nprint(json.dumps(out))")
        try:
            done = subprocess.run([str(python), "-c", code, *names], capture_output=True, text=True, timeout=60)
            found[game] = json.loads(done.stdout)
        except (OSError, ValueError, subprocess.SubprocessError):
            found[game] = None
    return found


def config_fingerprint():
    """A hash of the model settings that change cost or behaviour. The API key is never part of it."""
    settings = llm_settings()
    shown = {"provider": settings["LLM_PROVIDER"], "model": settings["LLM_MODEL"],
             "base_url_set": bool(settings["LLM_BASE_URL"]), "api_key_set": bool(settings["LLM_API_KEY"]),
             "max_retries": setting("LLM_MAX_RETRIES", "2"), "timeout_s": setting("LLM_TIMEOUT_SECONDS", "30"),
             "price_input_per_m": prices()[0], "price_output_per_m": prices()[1]}
    digest = hashlib.sha256(json.dumps(shown, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    return {"sha256_16": digest, "fields": shown}


def effective_services(player, games):
    """What each running game service says it uses (its /health has no secrets)."""
    seen = {}
    for game in games:
        try:
            body = player.http.get(f"{player.service_url(game)}/health").json()
            seen[game] = {"provider": body.get("provider"), "model": body.get("model")}
        except (httpx.HTTPError, ValueError):
            seen[game] = None
    return seen


def estimate_usd(games, runs):
    price_in, price_out = prices()
    return {game: EXPECTED_CALLS[game] * runs * (ESTIMATE_TOKENS_PER_CALL[game][0] * price_in +
                                                  ESTIMATE_TOKENS_PER_CALL[game][1] * price_out) / 1_000_000
            for game in games}


def write_extra(folder, extras):
    """calls_extra.csv: per-call data that is not in the fixed CSV columns."""
    columns = ["game", "run", "step", "started_at", "request_id", "usage_known", "cached_input_tokens",
               "reasoning_tokens"]
    with (Path(folder) / "calls_extra.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for row in extras:
            writer.writerow({key: "" if row.get(key) is None else row.get(key) for key in columns})


def extra_of(game, run, call):
    return {"game": game, "run": run, "step": call.get("step", ""), "started_at": iso(call["started"]),
            "request_id": call.get("request_id"),
            "usage_known": call.get("input_tokens") is not None and call.get("output_tokens") is not None,
            "cached_input_tokens": call.get("cached_input_tokens"), "reasoning_tokens": call.get("reasoning_tokens")}


def select_run(args):
    """Rebuild the final reports/ files from a stored run (no model calls)."""
    runs_dir = Path(args.reports_dir) / "runs"
    folder = runs_dir / args.select
    if not (folder / "meta.json").exists():
        print(f"No stored run {args.select} in {runs_dir}.")
        return 2
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    with (folder / "cost_report.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    summaries = {game: summary[game] for game in GAMES}
    baseline = None
    if args.baseline_run:
        base = runs_dir / args.baseline_run / "summary.json"
        baseline = {"file": f"reports/runs/{args.baseline_run}/summary.json",
                    "summary": json.loads(base.read_text(encoding="utf-8"))}
    if args.change_note:
        meta["change_note"] = Path(args.change_note).read_text(encoding="utf-8").strip()
    written = write_report(rows, summaries, meta, args.reports_dir, baseline)
    for path in written:
        print(f"Wrote {path} (from run {args.select})")
    return 0


# ---- main ---------------------------------------------------------------------------

def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Play each game with a fixed script and report cost and latency.")
    parser.add_argument("--runs", type=int, default=RUNS_PER_GAME, help="counted runs per game (default 20)")
    parser.add_argument("--warmup", type=int, default=WARMUP_RUNS, help="warm-up runs per game, not counted")
    parser.add_argument("--yes", "-y", action="store_true", help="do not ask 'Continue? (y/n)'")
    parser.add_argument("--base-url", default=None, help="gateway URL (default GATEWAY_URL or http://127.0.0.1:8300)")
    parser.add_argument("--via", choices=("direct", "gateway"), default="direct",
                        help="direct (default): call the games with the internal secret, as a signed-up benchmark "
                             "player; gateway: go through the gateway (its per-player limits apply)")
    parser.add_argument("--games", default=",".join(GAMES), help="comma-separated subset (default all three)")
    parser.add_argument("--reports-dir", default=str(ROOT / "reports"), help="where to write the files")
    parser.add_argument("--date", default=None, help="date in file names (default today, UTC)")
    parser.add_argument("--baseline", default=None, help="an earlier summary.json to compare against")
    parser.add_argument("--label", default="run", help="short name in the run id, e.g. baseline or after")
    parser.add_argument("--task", default="default",
                        help="spend-ledger task: SPENDING_LIMIT_USD caps all runs and evals of this task together")
    parser.add_argument("--run-only", action="store_true",
                        help="write only <reports-dir>/runs/<run_id>/, not the final files (pick one later with --select)")
    parser.add_argument("--select", default=None, help="rebuild the final files from a stored run id")
    parser.add_argument("--baseline-run", default=None, help="with --select: the stored run to compare against")
    parser.add_argument("--change-note", default=None, help="with --select: text file for 'One change ...'")
    return parser.parse_args(argv)


def confirm(args, games):
    total = 0
    estimate = estimate_usd(games, args.runs + args.warmup)
    print("Expected model calls:")
    for game in games:
        count = EXPECTED_CALLS[game] * (args.runs + args.warmup)
        total += count
        note = f" ({EXPECTED_NOTE[game]})" if game in EXPECTED_NOTE else ""
        print(f"  {game}: {EXPECTED_CALLS[game]} per game x {args.runs + args.warmup} games = {count}{note}")
    print(f"  total: about {total}")
    price_in, price_out = prices()
    print(f"Price-based estimate (prices {price_in}/{price_out} USD per million input/output tokens, about 2-3x "
          f"the measured tokens per call): " + ", ".join(f"{game} ${value:.4f}" for game, value in estimate.items())
          + f", total ${sum(estimate.values()):.4f}")
    if llm_settings()["LLM_PROVIDER"].lower() != "fake":
        limit = spending_limit()
        try:
            left = spend_ledger.require(args.task, limit, sum(estimate.values()), "This run")
        except spend_ledger.LedgerFull as error:
            print(f"Not started: {error}")
            return False
        print(f"Task '{args.task}': ${spend_ledger.spent(args.task):.4f} already spent, ${left:.4f} left of "
              f"${limit:.2f}.")
    settings = llm_settings()
    print(f"Provider {settings['LLM_PROVIDER']}, model {settings['LLM_MODEL']}, spending limit "
          f"{spending_limit() or 'none'} USD.")
    if args.yes:
        return True
    return input("Continue? (y/n) ").strip().lower() in ("y", "yes")


def main(argv=None):
    args = parse_args(argv)
    if args.select:
        return select_run(args)
    games = [game.strip() for game in args.games.split(",") if game.strip() in GAMES]
    if not games or args.runs < 1 or args.warmup < 0:
        print("Nothing to run.")
        return 2
    if not setting("INTERNAL_SECRET"):
        print("INTERNAL_SECRET is not set: report.py reads model calls from each game's /internal/calls.")
        return 2
    if not confirm(args, games):
        print("Stopped. Nothing was run.")
        return 1
    base_url = args.base_url or setting("GATEWAY_URL", "http://127.0.0.1:8300")
    player = Player(base_url, via=args.via)
    rows, actions, walls = [], {game: [] for game in GAMES}, {game: [] for game in GAMES}
    failures, spent, stopped = [], 0.0, False
    limit = spending_limit()
    real = llm_settings()["LLM_PROVIDER"].lower() != "fake"
    run_id = new_run_id(args.label)
    run_folder = Path(args.reports_dir) / "runs" / run_id
    if run_folder.exists():
        print(f"{run_folder} already exists; runs are never overwritten.")
        return 2
    started_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
    extras, counts, unknown_calls, retried = [], {game: 0 for game in GAMES}, {game: 0 for game in GAMES}, 0
    price_in, price_out = prices()
    per_game = estimate_usd(games, 1)
    services = effective_services(player, games)
    try:
        player.sign_up()
        for game in games:
            for run in [0] * args.warmup + list(range(1, args.runs + 1)):
                if real:
                    try:  # reserve one game in flight before starting it
                        spend_ledger.require(args.task, limit, per_game[game], f"{game} run {run}")
                    except spend_ledger.LedgerFull as error:
                        stopped = True
                        print(f"Stopping before the limit: {error}")
                        break
                player.clear_calls()
                taken, wall, error = play_one(game, SCENARIOS[game], player, run)
                calls = player.calls(game, run)
                counts[game] += len(calls)
                retried += sum(int(call.get("retries") or 0) for call in calls)
                if real:
                    spent += spend_ledger.add(args.task, "report.py", run_id, calls, price_in, price_out,
                                              note=f"{game} {'warm-up' if run == 0 else f'run {run}'}")
                else:  # the practice model: the plain per-run check still applies (tests use made-up prices)
                    spent += sum(cost(call) or 0.0 for call in calls)
                if run > 0:
                    rows.extend(to_row(game, run, call) for call in calls)
                    extras.extend(extra_of(game, run, call) for call in calls)
                    unknown_calls[game] += sum(1 for call in calls if cost(call) is None)
                    actions[game].extend(taken)
                    walls[game].append(wall)
                if error:
                    failures.append(f"{game} run {run}: {error}")
                label = "warm-up" if run == 0 else f"run {run}/{args.runs}"
                print(f"  {game} {label}: {len(calls)} calls, {wall:.2f}s" + (f", {error}" if error else ""))
                if not real and limit and spent >= limit:
                    stopped = True
                    break
            if stopped:
                break
    finally:
        player.clean_up()
    summaries = {game: summarise(game, [row for row in rows if row["game"] == game], actions[game], walls[game])
                 for game in GAMES}
    settings = llm_settings()
    price_in, price_out = prices()
    meta = {"price_input_per_m": price_in, "price_output_per_m": price_out, "provider": settings["LLM_PROVIDER"],
            "model": settings["LLM_MODEL"], "date": args.date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "percentile_method": "nearest-rank", "runs_per_game": args.runs, "warmup_runs": args.warmup,
            "stopped_early": stopped, "spending_limit_usd": limit}
    meta["arcade"] = arcade_totals(summaries, rows)
    meta["top_step"] = top_step(rows)
    meta.update({
        "run_id": run_id, "started_utc": started_utc,
        "ended_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git": git_revision(), "python": platform.python_version(), "dependencies": dependency_versions(),
        "config": config_fingerprint(), "services": services, "via": args.via, "games_run": games,
        "calls_including_warmup": counts, "retries_including_warmup": retried,
        "unknown_usage_calls": unknown_calls, "spent_usd_this_run": round(spent, 10),
        "ledger_task": args.task, "ledger_spent_usd": spend_ledger.spent(args.task) if real else 0.0,
        "failures": failures, "usage_source": "provider-returned usage only; blank = unknown",
    })
    baseline = None
    if args.baseline and Path(args.baseline).exists():
        baseline = {"file": args.baseline, "summary": json.loads(Path(args.baseline).read_text(encoding="utf-8"))}
    paths = list(write_report(rows, summaries, meta, run_folder, baseline, stem="cost_report"))
    write_extra(run_folder, extras)
    (run_folder / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    paths += [run_folder / "calls_extra.csv", run_folder / "meta.json"]
    if not args.run_only:
        paths += list(write_report(rows, summaries, meta, args.reports_dir, baseline))
    for path in paths:
        print(f"Wrote {path}")
    if failures:
        print(f"{len(failures)} run(s) had a problem:")
        for failure in failures:
            print("  " + failure)
    return 0


if __name__ == "__main__":
    sys.exit(main())
