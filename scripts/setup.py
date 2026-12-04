"""Set up a developer checkout: python scripts/setup.py

1. Checks Python 3.11+ (3.12 recommended for the AI frameworks) and Node.js (current LTS, 22 or newer).
2. Creates or updates one virtualenv per service (gateway, mystery, kitchen, quiz) and one at the repo root
   for report.py, evals, scripts and tests, and installs each requirements.txt into it.
3. Runs `npm install` in web/ (and `--build-web` builds the production pages).
Safe to run again: existing virtualenvs are reused. Never creates or reads .env (copy .env.example yourself).

  --only gateway,quiz   set up only these (names: root gateway mystery kitchen quiz web)
  --python PATH         the Python to create virtualenvs with (default: the one running this script)
  --build-web           also run the Nuxt production build (needed by start.py --web built and the Player build)
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
PYTHON_TARGETS = ("root", "gateway", "mystery", "kitchen", "quiz")
MIN_NODE = 22
NUXI = ROOT / "web" / "node_modules" / "@nuxt" / "cli" / "bin" / "nuxi.mjs"


def folder_of(target):
    return ROOT if target == "root" else ROOT / target


def venv_python(folder):
    return folder / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")


def run(command, cwd=ROOT):
    print("  $ " + " ".join(str(part) for part in command))
    return subprocess.run([str(part) for part in command], cwd=cwd).returncode == 0


def check_python(python):
    found = subprocess.run([python, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"],
                           capture_output=True, text=True)
    version = tuple(int(part) for part in found.stdout.strip().split(".")) if found.returncode == 0 else (0, 0)
    if version < (3, 11):
        print(f"Python 3.11 or newer is needed (found {found.stdout.strip() or 'none'}).")
        return False
    if version > (3, 12):
        print(f"Note: Python {version[0]}.{version[1]}. If CrewAI or ADK will not install, use --python with 3.12.")
    return True


def check_node():
    node = shutil.which("node")
    if not node:
        print(f"Node.js is not installed. Install the current LTS ({MIN_NODE} or newer) from https://nodejs.org")
        return False
    version = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v")
    major = int(version.split(".")[0]) if version else 0
    if major < MIN_NODE:
        print(f"Node.js {MIN_NODE} or newer is needed (found {version}).")
        return False
    return True


def setup_python(target, python):
    folder = folder_of(target)
    print(f"\n[{target}] virtualenv in {folder / '.venv'}")
    if not venv_python(folder).exists() and not run([python, "-m", "venv", folder / ".venv"]):
        return False
    pip = [venv_python(folder), "-m", "pip"]
    run([*pip, "install", "--quiet", "--upgrade", "pip"])
    return run([*pip, "install", "--quiet", "-r", folder / "requirements.txt"])


def setup_web(build):
    print("\n[web] npm install")
    npm_cli = Path(shutil.which("npm") or "npm")
    # npm's .cmd shim breaks when the path contains '&' on Windows, so call npm's JavaScript entry with node.
    npm_js = npm_cli.parent / "node_modules" / "npm" / "bin" / "npm-cli.js"
    npm = [shutil.which("node"), npm_js] if npm_js.exists() else [npm_cli]
    if not run([*npm, "install", "--no-fund", "--no-audit"], cwd=ROOT / "web"):
        return False
    if build:
        print("\n[web] production build")
        return run([shutil.which("node"), NUXI, "build"], cwd=ROOT / "web")
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description="Set up the AI Arcade for development.")
    parser.add_argument("--only", default="", help="comma-separated: root,gateway,mystery,kitchen,quiz,web")
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--build-web", action="store_true")
    args = parser.parse_args(argv)
    wanted = [name.strip() for name in args.only.split(",") if name.strip()] or [*PYTHON_TARGETS, "web"]
    unknown = set(wanted) - {*PYTHON_TARGETS, "web"}
    if unknown:
        print("Unknown target: " + ", ".join(sorted(unknown)))
        return 2
    if not check_python(args.python):
        return 1
    if "web" in wanted and not check_node():
        return 1
    failed = [target for target in PYTHON_TARGETS if target in wanted and not setup_python(target, args.python)]
    if "web" in wanted and not setup_web(args.build_web):
        failed.append("web")
    if failed:
        print("\nSetup failed for: " + ", ".join(failed) + ". Read the messages above.")
        return 1
    print("\nSetup finished.")
    if not (ROOT / ".env").exists():
        print("No .env yet: the practice model (LLM_PROVIDER=fake) is used. To use a real model, copy .env.example to"
              " .env and fill in the LLM_ settings yourself.")
    print("Start: python scripts/start.py    Stop: python scripts/stop.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
