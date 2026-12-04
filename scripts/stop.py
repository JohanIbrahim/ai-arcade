"""Stop everything scripts/start.py started (the PIDs in .arcade_pids.json): python scripts/stop.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arcade_runner as runner  # noqa: E402


def main():
    record = runner.load_pids()
    pids = record.get("pids") or {}
    if not pids:
        print("Nothing to stop: .arcade_pids.json is missing or empty.")
        runner.PID_FILE.unlink(missing_ok=True)
        return 0
    stopped = runner.stop_pids(pids)
    runner.PID_FILE.unlink(missing_ok=True)
    gone = sorted(set(pids) - set(stopped))
    if stopped:
        print("Stopped: " + ", ".join(stopped))
    if gone:
        print("Already stopped: " + ", ".join(gone))
    return 0


if __name__ == "__main__":
    sys.exit(main())
