"""Open Google ADK's developer UI for Quiz Showdown: python scripts/adk_web.py

Runs `adk web` from quiz/.venv on http://127.0.0.1:8000 with quiz/ as the agents folder, so the
`quiz_agents` package (root_agent = the panel) can be picked in the UI and its events, state and prompts
inspected (brief section 3.3). Uses the same model settings as the game (.env, or the practice model).
Ctrl+C stops it. This is a developer tool only; the arcade itself never runs it.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arcade_runner as runner  # noqa: E402

PORT = 8000


def adk_command(port=PORT):
    scripts = runner.venv_python("quiz").parent
    adk = scripts / ("adk.exe" if runner.WINDOWS else "adk")
    if adk.exists():
        return [str(adk), "web", "--host", runner.HOST, "--port", str(port), str(runner.ROOT / "quiz")]
    return [str(runner.venv_python("quiz")), "-m", "google.adk.cli", "web", "--host", runner.HOST,
            "--port", str(port), str(runner.ROOT / "quiz")]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run ADK's web UI for the quiz agents.")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--print", action="store_true", help="only print the command")
    args = parser.parse_args(argv)
    if not runner.venv_python("quiz").exists():
        print("quiz/.venv is missing: run python scripts/setup.py --only quiz")
        return 1
    command = adk_command(args.port)
    if args.print:
        print(" ".join(command))
        return 0
    env = dict(os.environ)
    env.update(runner.read_env_names(runner.ROOT / ".env"))
    env.setdefault("LLM_PROVIDER", "fake")
    env.setdefault("LLM_MODEL", "fake")
    env["PYTHONPATH"] = os.pathsep.join([str(runner.ROOT / "quiz"), str(runner.ROOT / "shared"),
                                         str(runner.ROOT / "harness")])
    print(f"ADK web UI: http://{runner.HOST}:{args.port}  (pick 'quiz_agents'; Ctrl+C to stop)")
    try:
        return subprocess.run(command, cwd=runner.ROOT / "quiz", env=env).returncode
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
