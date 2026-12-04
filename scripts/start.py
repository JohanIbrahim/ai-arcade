"""Start the whole arcade on this computer: python scripts/start.py

Starts gateway (8300), mystery (8301), kitchen (8302), quiz (8303) and the web app (3100) on 127.0.0.1,
records their PIDs in .arcade_pids.json, waits until /api/health says every game is up, and prints the address.
Stop everything with: python scripts/stop.py

  --mode developer   (default) settings from .env; SQLite in data_runtime/ unless DATABASE_URL is set
  --mode player      settings from the player's settings file, data in the player's data folder
  --web dev          run the Nuxt dev server (hot reload) instead of the built web/.output
  --https            also trust a local Caddy in front (run: caddy run --config Caddyfile)
  --foreground       stay attached; Ctrl+C stops everything
  --practice         force the practice model (LLM_PROVIDER=fake) whatever .env says: free, offline
"""
import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arcade_runner as runner  # noqa: E402

REQUIRED_FOR_REAL_MODEL = ("LLM_MODEL", "LLM_API_KEY")


def player_data_dir():
    if os.environ.get("ARCADE_DATA_DIR"):
        return Path(os.environ["ARCADE_DATA_DIR"])
    if runner.WINDOWS:
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "AIArcade"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "ai-arcade"


def settings_for(mode):
    """Overrides for the child processes: the developer's .env, or the player's saved settings."""
    if mode == "player":
        try:
            import player_settings
        except ImportError:
            return {}
        return player_settings.as_env(player_settings.load(player_data_dir()))
    return runner.read_env_names(runner.ROOT / ".env")


def database_target(url):
    """(kind, host, port, name) of DATABASE_URL, never the password. kind is 'PostgreSQL' or 'SQLite'."""
    from urllib.parse import urlsplit
    if not url or url.startswith("sqlite"):
        return "SQLite", None, None, (url or "").split("///", 1)[-1]
    parts = urlsplit(url)
    return "PostgreSQL", parts.hostname or "localhost", parts.port or 5432, parts.path.lstrip("/")


def check(mode, web, overrides):
    problems = []
    if sys.version_info < (3, 11):
        problems.append("Python 3.11 or newer is needed.")
    for name in runner.PYTHON_SERVICES:
        if not runner.venv_python(name).exists():
            problems.append(f"{name}/.venv is missing: run python scripts/setup.py")
    if not (runner.shutil.which("node")):
        problems.append("Node.js is not installed (https://nodejs.org, current LTS).")
    if web == "dev" and not runner.NUXI.exists():
        problems.append("web/node_modules is missing: run python scripts/setup.py")
    if web == "built" and not runner.WEB_SERVER.exists():
        problems.append("The web app is not built: run python scripts/setup.py --build-web (or use --web dev)")
    provider = (overrides.get("LLM_PROVIDER") or os.environ.get("LLM_PROVIDER") or "fake").lower()
    if provider != "fake":
        for name in REQUIRED_FOR_REAL_MODEL:
            if not (overrides.get(name) or os.environ.get(name)) and not (name == "LLM_API_KEY" and provider == "ollama"):
                problems.append(f"{name} is not set but LLM_PROVIDER={provider}. Add it to .env (or use fake).")
    kind, host, port, name = database_target(overrides.get("DATABASE_URL") or os.environ.get("DATABASE_URL"))
    if kind == "PostgreSQL" and not runner.port_in_use(port, host):
        problems.append(f"PostgreSQL is not answering on {host}:{port}. Start it (Windows: Services > "
                        f"postgresql-x64-<version> > Start), then try again.")
    busy = [f"{name} ({port})" for name, port in runner.PORTS.items() if runner.port_in_use(port)]
    if busy:
        problems.append("These ports are already in use: " + ", ".join(busy) +
                        ". Is the arcade already running (python scripts/stop.py) or docker compose up?")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description="Start the AI Arcade on this computer.")
    parser.add_argument("--mode", choices=["developer", "player"], default="developer")
    parser.add_argument("--web", choices=["built", "dev"], default=None)
    parser.add_argument("--https", action="store_true")
    parser.add_argument("--foreground", action="store_true")
    parser.add_argument("--practice", action="store_true")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args(argv)

    if runner.load_pids().get("pids") and any(runner.pid_alive(int(p)) for p in runner.load_pids()["pids"].values()):
        print("The arcade is already running. Stop it first: python scripts/stop.py")
        return 1
    web = args.web or ("built" if runner.WEB_SERVER.exists() else "dev")
    overrides = settings_for(args.mode)
    if args.practice:
        overrides = {key: value for key, value in overrides.items() if not key.startswith("LLM_")}
        overrides["LLM_PROVIDER"] = "fake"
    problems = check(args.mode, web, overrides)
    if problems:
        print("Cannot start:")
        for problem in problems:
            print("  - " + problem)
        return 1

    data_dir = player_data_dir() if args.mode == "player" else runner.ROOT / "data_runtime"
    env = runner.service_env(args.mode, data_dir, overrides, https=args.https)
    log_dir = Path(env["LOG_DIR"])
    print(f"Starting the arcade ({args.mode} mode, {env['LLM_PROVIDER']} model, web: {web})...")
    pids = runner.launch(env, log_dir, web=web, detach=not args.foreground)
    runner.save_pids(pids, args.mode, data_dir)

    def alive():
        return all(runner.pid_alive(pid) for pid in pids.values())

    state = runner.wait_healthy(args.timeout, alive=alive)
    if not runner.all_healthy(state):
        down = [name for name, pid in pids.items() if not runner.pid_alive(pid)]
        print("The arcade did not become healthy." + (f" Stopped early: {', '.join(down)}." if down else ""))
        print(f"Look at the logs in {log_dir} (*.out), then run python scripts/stop.py")
        runner.stop_pids(pids)
        runner.PID_FILE.unlink(missing_ok=True)
        return 1
    print("All services are up: gateway, mystery, kitchen, quiz, web.")
    kind, host, port, name = database_target(env.get("DATABASE_URL"))
    if kind == "PostgreSQL":
        print(f"Database: PostgreSQL, database '{name}' on {host}:{port}")
    else:
        print(f"Database: SQLite ({name}). The developer setup uses PostgreSQL: set DATABASE_URL in .env "
              "(see RUNNING.md, part B).")
    if env["LLM_PROVIDER"] == "fake":
        print("Using the practice model (LLM_PROVIDER=fake): free, offline, canned answers.")
    print(f"Open {runner.WEB_URL}" + ("  (or https://arcade.localhost through Caddy)" if args.https else ""))
    print(f"Logs: {log_dir}    Stop: python scripts/stop.py")
    if not args.foreground:
        return 0
    try:
        while alive():
            time.sleep(1)
        print("A service stopped; shutting the rest down.")
    except KeyboardInterrupt:
        print("Stopping...")
    runner.stop_pids(pids)
    runner.PID_FILE.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
