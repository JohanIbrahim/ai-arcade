"""Build the Player bundle for this computer's system: python scripts/build_player.py

Makes dist/ai-arcade-player-<os>-<arch>/ (and a .zip on Windows, .tar.gz on Linux) holding everything a player
needs, with nothing to install:
  runtime/python/   a Python 3.12 runtime (--python-runtime: a standalone build; default: this Python's own install)
  runtime/node/     the node executable that runs the built web pages
  app/shared, app/harness, app/<service>/ (code, no tests) and app/<service>/_deps/ (that service's packages)
  app/web/.output/  the built Nuxt pages and server
  app/launcher/     player_launcher.py, player_settings.py, arcade_runner.py
  AI Arcade.exe (PyInstaller, when installed) or "Start AI Arcade.cmd" / start-ai-arcade.sh, plus bundle.json
Each service keeps its own packages folder because the frameworks pin different versions (one frozen
interpreter for all four cannot satisfy them). The bundle never contains .env, databases, keys, logs, test
accounts or developer data: audit() checks the finished folder and the build fails if anything slipped in.

  --dry-run            only print the plan and check the sources; copy and install nothing
  --python-runtime DIR a relocatable Python 3.12 (python-build-standalone in CI); default: sys.base_prefix
  --skip-web-build     use the existing web/.output
  --no-archive         leave only the folder
"""
import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
SERVICES = ("gateway", "mystery", "kitchen", "quiz")
LAUNCHER_FILES = ("player_launcher.py", "player_settings.py", "arcade_runner.py", "service_boot.py")
SKIP_DIRS = {".venv", "venv", "__pycache__", ".pytest_cache", "tests", "node_modules", ".nuxt", "data_runtime",
             "checkpoints", "logs", ".git"}
SKIP_FILES = re.compile(r"(^|[\\/])(\.env(\..*)?|.*\.(db|sqlite3?|pem|key|log|pyc)|calls\.jsonl|"
                        r"player_settings\.json|dev_secrets\.env)$", re.I)
DEV_ONLY_PACKAGES = re.compile(r"^(pytest|fakeredis)\b", re.I)
FORBIDDEN_IN_BUNDLE = re.compile(r"(^|/)(\.env(\..*)?|.*\.(db|sqlite3?|pem|key)|player_settings\.json|"
                                 r"dev_secrets\.env|calls\.jsonl|.*\.jsonl)$", re.I)
KEY_SHAPES = re.compile(rb"sk-(?:ant-|proj-|or-v1-)[A-Za-z0-9_\-]{20,}|AIza[0-9A-Za-z_\-]{35}")


def system_tag():
    system = {"windows": "windows", "linux": "linux", "darwin": "macos"}.get(platform.system().lower(), "other")
    machine = platform.machine().lower()
    arch = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(machine, machine)
    return f"{system}-{arch}"


def bundle_name():
    return f"ai-arcade-player-{system_tag()}"


def run(command, cwd=ROOT, dry=False):
    print("  $ " + " ".join(str(part) for part in command))
    if dry:
        return True
    return subprocess.run([str(part) for part in command], cwd=cwd).returncode == 0


def runtime_python(runtime_dir):
    return runtime_dir / ("python.exe" if WINDOWS else "bin/python3")


def requirements_for_player(service, folder):
    lines = [line for line in (ROOT / service / "requirements.txt").read_text(encoding="utf-8").splitlines()
             if line.strip() and not DEV_ONLY_PACKAGES.match(line.strip())]
    path = folder / f"requirements-{service}.txt"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def copy_tree(source, target, skip_dirs=SKIP_DIRS):
    def ignore(folder, names):
        return [name for name in names
                if name in skip_dirs or SKIP_FILES.search(name)]
    shutil.copytree(source, target, ignore=ignore, dirs_exist_ok=True)


def copy_web_output(source, target):
    """The built Nuxt server imports its own trimmed node_modules (.output/server/node_modules) at run time, so
    that folder must ship; everything else follows the usual skip rules."""
    copy_tree(source, target, skip_dirs=SKIP_DIRS - {"node_modules"})


def plan(args, out):
    runtime = Path(args.python_runtime) if args.python_runtime else Path(sys.base_prefix)
    node = shutil.which("node")
    steps = []
    if not args.skip_web_build:
        steps.append(("build the web pages", "node nuxi build in web/"))
    steps += [
        ("copy the Python runtime", f"{runtime} -> {out / 'runtime' / 'python'}"),
        ("copy node", f"{node} -> {out / 'runtime' / 'node'}"),
        ("copy code", "shared, harness, " + ", ".join(SERVICES) + " (no tests, caches, .env or data)"),
        *[(f"install {service} packages", f"requirements.txt without pytest/fakeredis -> app/{service}/_deps")
          for service in SERVICES],
        ("copy the web build", "web/.output -> app/web/.output"),
        ("copy the launcher", ", ".join(LAUNCHER_FILES) + " -> app/launcher"),
        ("make the start file", "PyInstaller 'AI Arcade' when installed, else a .cmd / .sh starter"),
        ("audit", "no .env, databases, keys, settings, logs or key-shaped strings"),
    ]
    if not args.no_archive:
        steps.append(("archive", f"{out}.{'zip' if WINDOWS else 'tar.gz'}"))
    return steps, runtime, node


def check_sources(args, runtime, node):
    problems = []
    for service in SERVICES:
        if not (ROOT / service / "requirements.txt").exists():
            problems.append(f"{service}/requirements.txt is missing")
    if args.skip_web_build and not (ROOT / "web" / ".output" / "server" / "index.mjs").exists():
        problems.append("web/.output is missing: build the web app or drop --skip-web-build")
    if not node:
        problems.append("node is not on PATH")
    python = runtime_python(runtime) if args.python_runtime else Path(sys.executable)
    if not python.exists():
        problems.append(f"no Python in the runtime folder ({python})")
    if sys.version_info[:2] != (3, 12) and not args.python_runtime:
        print(f"Note: building with Python {sys.version_info[0]}.{sys.version_info[1]}; the frameworks are "
              "pinned and tested on 3.12.")
    for name in LAUNCHER_FILES:
        if not (ROOT / "scripts" / name).exists():
            problems.append(f"scripts/{name} is missing")
    return problems


def write_starters(out):
    launcher = "app/launcher/player_launcher.py"
    if WINDOWS:
        (out / "Start AI Arcade.cmd").write_text(
            "@echo off\r\ncd /d \"%~dp0\"\r\nstart \"\" \"runtime\\python\\pythonw.exe\" \"" +
            launcher.replace("/", "\\") + "\"\r\n", encoding="utf-8")
    else:
        starter = out / "start-ai-arcade.sh"
        starter.write_text("#!/bin/sh\ncd \"$(dirname \"$0\")\"\nexec runtime/python/bin/python3 " + launcher +
                           " \"$@\"\n", encoding="utf-8")
        starter.chmod(0o755)
        (out / "ai-arcade.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=AI Arcade\nComment=Three AI games\n"
            "Exec=sh -c '\"$(dirname \"%k\")/start-ai-arcade.sh\"'\nTerminal=false\nCategories=Game;\n",
            encoding="utf-8")


def freeze_launcher(out):
    """A small native 'AI Arcade' program that runs the bundled launcher (only when PyInstaller is installed)."""
    if shutil.which("pyinstaller") is None:
        return False
    stub = out / "_build" / "ai_arcade_start.py"
    stub.parent.mkdir(parents=True, exist_ok=True)
    stub.write_text(
        "import os, subprocess, sys\n"
        "here = os.path.dirname(sys.executable)\n"
        "python = os.path.join(here, 'runtime', 'python', 'pythonw.exe' if os.name == 'nt' else 'bin/python3')\n"
        "sys.exit(subprocess.call([python, os.path.join(here, 'app', 'launcher', 'player_launcher.py'),"
        " *sys.argv[1:]], cwd=here))\n", encoding="utf-8")
    ok = run(["pyinstaller", "--onefile", "--noconsole", "--name", "AI Arcade", "--distpath", out,
              "--workpath", out / "_build" / "work", "--specpath", out / "_build", stub])
    shutil.rmtree(out / "_build", ignore_errors=True)
    return ok


def audit(folder):
    """Everything that must never ship. Returns a list of problems (empty = clean)."""
    folder = Path(folder)
    problems = []
    for path in folder.rglob("*"):
        relative = path.relative_to(folder).as_posix()
        if path.is_file() and FORBIDDEN_IN_BUNDLE.search(relative):
            # Packages may ship test fixtures with these names; only our own folders matter for .jsonl.
            if relative.endswith(".jsonl") and "/_deps/" in relative:
                continue
            # Packages ship public CA bundles and public keys (certifi, grpc, botocore, litellm) and
            # .env.example templates (crewai_cli). Allowed only inside _deps and only with no private key in them.
            if "/_deps/" in relative and (relative.endswith(".pem") or relative.endswith("/.env.example")) \
                    and b"PRIVATE KEY" not in path.read_bytes():
                continue
            problems.append(f"{relative} must not be in the bundle")
        if path.is_dir() and path.name in ("tests", "data_runtime", ".venv") and "/_deps/" not in f"/{relative}/" \
                and "runtime/" not in relative:
            problems.append(f"{relative}/ must not be in the bundle")
    for path in (folder / "app").rglob("*") if (folder / "app").exists() else []:
        if path.is_file() and "_deps" not in path.parts and path.suffix in (".py", ".json", ".mjs", ".js", ".txt"):
            if KEY_SHAPES.search(path.read_bytes()):
                problems.append(f"{path.relative_to(folder).as_posix()} contains something shaped like an API key")
    return problems


def archive(out):
    if WINDOWS:
        target = out.with_suffix(".zip")
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as bundle:
            for path in out.rglob("*"):
                bundle.write(path, Path(out.name) / path.relative_to(out))
    else:
        target = out.parent / f"{out.name}.tar.gz"
        with tarfile.open(target, "w:gz") as bundle:
            bundle.add(out, arcname=out.name)
    return target


def build(args, out):
    runtime = Path(args.python_runtime) if args.python_runtime else Path(sys.base_prefix)
    if out.exists():
        shutil.rmtree(out)
    (out / "app").mkdir(parents=True)
    if not args.skip_web_build:
        nuxi = ROOT / "web" / "node_modules" / "@nuxt" / "cli" / "bin" / "nuxi.mjs"
        if not run([shutil.which("node"), nuxi, "build"], cwd=ROOT / "web"):
            return "the web build failed"
    print("Copying the Python runtime...")
    shutil.copytree(runtime, out / "runtime" / "python",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "site-packages", "test", "tests",
                                                  "idlelib", "turtledemo", "Doc", "Tools", "include"))
    (out / "runtime" / "python" / "Lib" / "site-packages" if WINDOWS else
     out / "runtime" / "python" / "lib").mkdir(parents=True, exist_ok=True)
    node_dir = out / "runtime" / "node"
    node_dir.mkdir(parents=True)
    shutil.copy2(shutil.which("node"), node_dir / ("node.exe" if WINDOWS else "node"))
    for folder in ("shared", "harness", *SERVICES):
        copy_tree(ROOT / folder, out / "app" / folder)
    # Install with the source runtime: the copy leaves out site-packages, so it has no pip. Same version and
    # ABI, and --target puts the packages in the bundle, so the result is the same.
    python = runtime_python(runtime) if args.python_runtime else Path(sys.executable)
    scratch = out / "_requirements"
    scratch.mkdir()
    for service in SERVICES:
        print(f"Installing {service} packages...")
        if not run([python, "-m", "pip", "install", "--quiet", "--no-warn-script-location", "--target",
                    out / "app" / service / "_deps", "-r", requirements_for_player(service, scratch)]):
            return f"installing {service} packages failed"
    shutil.rmtree(scratch)
    copy_web_output(ROOT / "web" / ".output", out / "app" / "web" / ".output")
    (out / "app" / "launcher").mkdir()
    for name in LAUNCHER_FILES:
        shutil.copy2(ROOT / "scripts" / name, out / "app" / "launcher" / name)
    (out / "bundle.json").write_text(json.dumps({
        "name": "AI Arcade", "system": system_tag(),
        "python": "runtime/python/" + ("python.exe" if WINDOWS else "bin/python3"),
        "node": "runtime/node/" + ("node.exe" if WINDOWS else "node"),
        "app": "app"}, indent=2), encoding="utf-8")
    if not freeze_launcher(out):
        print("PyInstaller is not installed: using a starter script instead of 'AI Arcade.exe'.")
    write_starters(out)
    problems = audit(out)
    if problems:
        return "the bundle failed its audit:\n  " + "\n  ".join(problems[:20])
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the AI Arcade Player bundle.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--python-runtime", default=None)
    parser.add_argument("--skip-web-build", action="store_true")
    parser.add_argument("--no-archive", action="store_true")
    parser.add_argument("--dist", default=str(ROOT / "dist"))
    args = parser.parse_args(argv)
    out = Path(args.dist) / bundle_name()
    steps, runtime, node = plan(args, out)
    print(f"Player bundle for {system_tag()}: {out}")
    for number, (step, detail) in enumerate(steps, 1):
        print(f"  {number}. {step}: {detail}")
    problems = check_sources(args, runtime, node)
    if problems:
        print("Cannot build:\n  " + "\n  ".join(problems))
        return 1
    if args.dry_run:
        print("Dry run: sources look complete; nothing was copied or installed.")
        return 0
    error = build(args, out)
    if error:
        print("Build failed: " + error)
        return 1
    if not args.no_archive:
        print(f"Archive: {archive(out)}")
    print(f"Done: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
