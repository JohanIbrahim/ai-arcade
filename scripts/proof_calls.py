"""Evidence for real gameplay played by hand in the browser: python scripts/proof_calls.py clear|save <run_id> <game>

clear  empties every game's call list (GET/DELETE /internal/calls, internal secret from .env).
save   writes docs/proof/<run_id>/calls_<game>.json: one line per model call with step, UTC times, latency,
       provider-returned tokens (null = unknown), outcome, retries, model and request id. No prompts, replies,
       keys or emails. It also adds the cost to the spend ledger (--task, default 130e) and prints a summary.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for folder in ("shared", "harness"):
    sys.path.insert(0, str(ROOT / folder))

import httpx  # noqa: E402

import spend_ledger  # noqa: E402
from arcade import llm_settings, setting  # noqa: E402

GAMES = ("mystery", "kitchen", "quiz")
DEFAULTS = {"mystery": "http://127.0.0.1:8301", "kitchen": "http://127.0.0.1:8302", "quiz": "http://127.0.0.1:8303"}
KEEP = ("step", "input_tokens", "output_tokens", "cached_input_tokens", "reasoning_tokens", "usage_known", "model",
        "outcome", "retries", "request_id", "player_id")


def url(game):
    return setting(f"{game.upper()}_URL", DEFAULTS[game]).rstrip("/")


def headers():
    return {"x-internal-secret": setting("INTERNAL_SECRET")}


def iso(seconds):
    return datetime.fromtimestamp(float(seconds), timezone.utc).isoformat(timespec="milliseconds")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("clear", "save"))
    parser.add_argument("run_id", nargs="?")
    parser.add_argument("game", nargs="?", choices=GAMES)
    parser.add_argument("--task", default="130e")
    args = parser.parse_args(argv)
    if args.action == "clear":
        for game in GAMES:
            httpx.delete(f"{url(game)}/internal/calls", headers=headers(), timeout=10).raise_for_status()
        print("Cleared the call lists of all three games.")
        return 0
    calls = httpx.get(f"{url(args.game)}/internal/calls", headers=headers(), timeout=10).json()["calls"]
    rows = [{**{key: call.get(key) for key in KEEP}, "started_at": iso(call["started"]),
             "ended_at": iso(call["ended"]), "latency_s": round(float(call["seconds"]), 3)} for call in calls]
    price_in = float(setting("PRICE_INPUT_PER_M", "0") or 0)
    price_out = float(setting("PRICE_OUTPUT_PER_M", "0") or 0)
    cost = spend_ledger.add(args.task, "ui-gameplay", args.run_id, calls, price_in, price_out, note=args.game)
    folder = ROOT / "docs" / "proof" / args.run_id
    folder.mkdir(parents=True, exist_ok=True)
    settings = llm_settings()
    health = httpx.get(f"{url(args.game)}/health", timeout=10).json()
    out = {"run_id": args.run_id, "game": args.game, "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "service_health": {"provider": health.get("provider"), "model": health.get("model")},
           "settings": {"provider": settings["LLM_PROVIDER"], "model": settings["LLM_MODEL"]},
           "prices_per_million": {"input": price_in, "output": price_out}, "cost_usd": cost,
           "calls": len(rows), "unknown_usage_calls": sum(1 for row in rows if not row["usage_known"]),
           "retries": sum(int(row["retries"] or 0) for row in rows),
           "input_tokens": sum(row["input_tokens"] or 0 for row in rows),
           "output_tokens": sum(row["output_tokens"] or 0 for row in rows),
           "latency_s_total": round(sum(row["latency_s"] for row in rows), 3), "rows": rows}
    path = folder / f"calls_{args.game}.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"{args.game}: {out['calls']} calls, {out['input_tokens']} in / {out['output_tokens']} out tokens, "
          f"unknown {out['unknown_usage_calls']}, retries {out['retries']}, ${cost:.6f}; ledger total "
          f"${spend_ledger.spent(args.task):.6f}. Saved {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
