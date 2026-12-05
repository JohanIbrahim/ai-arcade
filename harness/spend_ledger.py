"""One spending ceiling for a whole task, shared by report.py and evals/run.py.

SPENDING_LIMIT_USD used to be checked per report run only, so two benchmarks plus the evals could spend it
several times over. The ledger keeps a running total per task name in data_runtime/spend/<task>.json
(git-ignored, never reset by these tools; delete the file by hand to start a new task):

  remaining(task, ceiling)              money left under the ceiling
  require(task, ceiling, needed, what)  stop (LedgerFull) before work whose estimate would cross it
  add(task, source, run_id, calls)      record what the calls cost, from the provider's own usage

Calls whose usage the provider did not return are priced at UNKNOWN_CALL_TOKENS (a deliberately high
reservation), so an unknown never makes the total look smaller than it may be.
"""
import json
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNKNOWN_CALL_TOKENS = (4000, 2000)


class LedgerFull(RuntimeError):
    pass


def folder():
    base = os.environ.get("ARCADE_DATA_DIR", "").strip()
    return (Path(base) if base else ROOT / "data_runtime") / "spend"


def path(task):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", task or "default")
    return folder() / f"{safe}.json"


def load(task):
    file = path(task)
    if not file.exists():
        return {"task": task, "entries": []}
    return json.loads(file.read_text(encoding="utf-8"))


def spent(task):
    return round(sum(float(entry["cost_usd"]) for entry in load(task)["entries"]), 10)


def remaining(task, ceiling):
    return round(float(ceiling) - spent(task), 10)


def require(task, ceiling, needed, what):
    if not ceiling or ceiling <= 0:
        raise LedgerFull("SPENDING_LIMIT_USD is missing or not a positive number: set a finite limit first.")
    left = remaining(task, ceiling)
    if needed > left:
        raise LedgerFull(f"{what} needs up to ${needed:.4f} but only ${left:.4f} of the ${ceiling:.2f} task "
                         f"limit is left (task '{task}').")
    return left


def call_cost(call, price_in, price_out):
    """(cost_usd, known): the provider's usage at the given prices, or the unknown-call reservation."""
    tokens_in, tokens_out = call.get("input_tokens"), call.get("output_tokens")
    if tokens_in is None or tokens_out is None:
        tokens_in, tokens_out = UNKNOWN_CALL_TOKENS
        return (tokens_in * price_in + tokens_out * price_out) / 1_000_000, False
    return (int(tokens_in) * price_in + int(tokens_out) * price_out) / 1_000_000, True


def add(task, source, run_id, calls, price_in, price_out, note=""):
    calls = list(calls)
    total, unknown = 0.0, 0
    for call in calls:
        value, known = call_cost(call, price_in, price_out)
        total += value
        unknown += 0 if known else 1
    data = load(task)
    data["entries"].append({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "source": source,
                            "run_id": run_id, "calls": len(calls), "unknown_usage_calls": unknown,
                            "cost_usd": round(total, 10), "note": note})
    file = path(task)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temp.replace(file)
    return round(total, 10)
