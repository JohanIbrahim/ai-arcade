"""Cost and latency report (Stage 9).

Plays every game with a fixed script, RUNS_PER_GAME counted times after WARMUP_RUNS warm-up
runs, reads the model calls each game service recorded, and writes:
  reports/cost_report_<date>.csv   one row per model call (warm-up excluded)
  reports/summary.json             the numbers, all recomputable from the CSV
  reports/cost_report_<date>.md    the readable report

Usage:  python report.py --runs 20 --yes
LLM_PROVIDER=fake (the default) costs nothing. A real provider is only used when .env says so.
"""
import argparse
import csv
import json
import math
import secrets
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for folder in ("shared", "harness"):
    if str(ROOT / folder) not in sys.path:
        sys.path.insert(0, str(ROOT / folder))

import httpx  # noqa: E402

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
        step for _ in range(5) for step in (("POST", "games/{id}/next", {}),
                                            ("POST", "games/{id}/answer", {"choice": 0}),
                                            ("POST", "games/{id}/finish", {}))
    ],
}
EXPECTED_CALLS = {"mystery": 5, "kitchen": 3, "quiz": 30}
EXPECTED_NOTE = {"kitchen": "3 when the first dish passes, up to 7 with two redos"}
KITCHEN_DONE = ("served", "refused", "failed")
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


def cost(call):
    price_in, price_out = prices()
    return (int(call.get("input_tokens") or 0) * price_in + int(call.get("output_tokens") or 0) * price_out) / 1_000_000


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
        "input_tokens": int(call.get("input_tokens") or 0), "output_tokens": int(call.get("output_tokens") or 0),
        "cost_usd": round(cost(call), 10), "outcome": call.get("outcome") or "ok",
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
    per_run_cost = [sum(float(row["cost_usd"]) for row in by_run[run]) for run in runs]
    per_run_in = [sum(int(row["input_tokens"]) for row in by_run[run]) for run in runs]
    per_run_out = [sum(int(row["output_tokens"]) for row in by_run[run]) for run in runs]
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
        totals[key] = totals.get(key, 0.0) + float(row["cost_usd"])
    everything = sum(totals.values())
    if not totals:
        return None
    (game, step), spent = max(totals.items(), key=lambda item: item[1])
    tokens = {}
    for row in rows:
        key = (row["game"], row["step"])
        tokens[key] = tokens.get(key, 0) + int(row["input_tokens"]) + int(row["output_tokens"])
    if everything == 0:
        (game, step), _ = max(tokens.items(), key=lambda item: item[1])
        spent = 0.0
    return {"game": game, "step": step, "cost_usd": round(spent, 10),
            "share": round(spent / everything, 6) if everything else 0.0,
            "tokens": tokens[(game, step)], "token_share": round(tokens[(game, step)] / max(1, sum(tokens.values())), 6)}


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
        lines += ["", "[STUDENT TO FILL] Name the change you made between the two runs and say in one sentence "
                  "whether it was worth it.", ""]
    else:
        lines += ["[STUDENT TO FILL] Pick one change (a cheaper model for a simple step such as the quiz host or "
                  "the mystery narrator, a shorter prompt, parallel calls, or caching), make it, run "
                  "`python report.py --runs 20 --yes --baseline reports/summary.json` again (copy the old "
                  "summary first) and the table of before and after appears here.", ""]
    lines += ["## Files", "", f"- `cost_report_{meta['date']}.csv`: one row per model call, warm-up excluded.",
              "- `summary.json`: these numbers; every one can be recomputed from the CSV "
              "(whole-game latency = first call start to last call end in each run).", ""]
    return "\n".join(lines)


def write_report(rows, summaries, meta, folder, baseline=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    date = meta["date"]
    csv_path = folder / f"cost_report_{date}.csv"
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
    md_path = folder / f"cost_report_{date}.md"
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
    return parser.parse_args(argv)


def confirm(args, games):
    total = 0
    print("Expected model calls:")
    for game in games:
        count = EXPECTED_CALLS[game] * (args.runs + args.warmup)
        total += count
        note = f" ({EXPECTED_NOTE[game]})" if game in EXPECTED_NOTE else ""
        print(f"  {game}: {EXPECTED_CALLS[game]} per game x {args.runs + args.warmup} games = {count}{note}")
    print(f"  total: about {total}")
    settings = llm_settings()
    print(f"Provider {settings['LLM_PROVIDER']}, model {settings['LLM_MODEL']}, spending limit "
          f"{spending_limit() or 'none'} USD.")
    if args.yes:
        return True
    return input("Continue? (y/n) ").strip().lower() in ("y", "yes")


def main(argv=None):
    args = parse_args(argv)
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
    try:
        player.sign_up()
        for game in games:
            for run in [0] * args.warmup + list(range(1, args.runs + 1)):
                player.clear_calls()
                taken, wall, error = play_one(game, SCENARIOS[game], player, run)
                calls = player.calls(game, run)
                spent += sum(cost(call) for call in calls)
                if run > 0:
                    rows.extend(to_row(game, run, call) for call in calls)
                    actions[game].extend(taken)
                    walls[game].append(wall)
                if error:
                    failures.append(f"{game} run {run}: {error}")
                label = "warm-up" if run == 0 else f"run {run}/{args.runs}"
                print(f"  {game} {label}: {len(calls)} calls, {wall:.2f}s" + (f", {error}" if error else ""))
                if limit and spent >= limit:
                    stopped = True
                    print(f"Spending limit {limit} USD reached ({spent:.4f} USD). Stopping early.")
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
    baseline = None
    if args.baseline and Path(args.baseline).exists():
        baseline = {"file": args.baseline, "summary": json.loads(Path(args.baseline).read_text(encoding="utf-8"))}
    paths = write_report(rows, summaries, meta, args.reports_dir, baseline)
    for path in paths:
        print(f"Wrote {path}")
    if failures:
        print(f"{len(failures)} run(s) had a problem:")
        for failure in failures:
            print("  " + failure)
    return 0


if __name__ == "__main__":
    sys.exit(main())
