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
  --version X.Y.Z      version for Setup.exe (default 1.0.0)
  --no-installer       Windows: do not make Setup.exe
  --installer-only     Windows: make Setup.exe from the bundle folder already built (it is audited again)
On Windows, when Inno Setup is installed, the build also makes AI-Arcade-Setup-<version>.exe next to the folder:
the one file a player downloads and double-clicks (installer/ai_arcade.iss).
"""
import argparse
import json
import os
import platform
import re
import shutil
import stat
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
    if WINDOWS and not args.no_installer:
        steps.append(("installer", f"Inno Setup -> AI-Arcade-Setup-{args.version}.exe (Start menu, uninstaller)"))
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


def _png(size, pixel):
    """A size x size RGBA PNG; pixel(x, y) returns (r, g, b, a). Standard library only."""
    import struct
    import zlib

    rows = b"".join(b"\x00" + bytes(channel for x in range(size) for channel in pixel(x, y)) for y in range(size))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def write_icon(path):
    """The app icon (Start menu, desktop, Setup.exe, the window): a dark rounded square with three dots, one per
    game. Drawn in code so the repository holds no binary art; a .ico of PNG images at 16, 32, 48 and 256 px."""
    import struct

    def pixel_for(size):
        def pixel(x, y):
            u, v = (x + 0.5) / size, (y + 0.5) / size
            corner = 0.22
            dx, dy = max(corner - u, 0, u - (1 - corner)), max(corner - v, 0, v - (1 - corner))
            if dx * dx + dy * dy > corner * corner:
                return (0, 0, 0, 0)
            for cx, colour in ((0.27, (239, 83, 80)), (0.5, (255, 202, 40)), (0.73, (66, 165, 245))):
                if (u - cx) ** 2 + (v - 0.5) ** 2 <= 0.095 ** 2:
                    return (*colour, 255)
            shade = int(40 + 30 * (1 - v))
            return (shade, shade - 10, shade + 40, 255)
        return pixel

    sizes = (16, 32, 48, 256)
    images = [_png(size, pixel_for(size)) for size in sizes]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = b""
    for size, image in zip(sizes, images):
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(image), offset)
        offset += len(image)
    Path(path).write_bytes(header + entries + b"".join(images))
    return Path(path)


ISS = ROOT / "installer" / "ai_arcade.iss"


def find_iscc():
    """Inno Setup's compiler: on PATH, or where its installer (or winget, per user) puts it."""
    found = shutil.which("iscc") or shutil.which("ISCC")
    if found:
        return Path(found)
    places = [Path(os.environ[name]) / sub for name, sub in (("LOCALAPPDATA", "Programs"), ("ProgramFiles(x86)", ""),
                                                            ("ProgramFiles", "")) if os.environ.get(name)]
    for place in places:
        candidate = place / "Inno Setup 6" / "ISCC.exe"
        if candidate.exists():
            return candidate
    return None


def build_installer(out, version, iscc=None):
    """Setup.exe from the finished, audited bundle folder. Returns the path, or None when it failed."""
    iscc = iscc or find_iscc()
    if iscc is None:
        print("Inno Setup is not installed, so no Setup.exe was made (winget install JRSoftware.InnoSetup).")
        return None
    if not (out / "app" / "launcher" / "arcade.ico").exists():
        write_icon(out / "app" / "launcher" / "arcade.ico")
    print("Making the installer (this compresses about 1.5 GB and takes a while)...")
    if not run([iscc, "/Q", f"/DSourceDir={out}", f"/DOutputDir={out.parent}", f"/DAppVersion={version}", ISS]):
        return None
    setup = out.parent / f"AI-Arcade-Setup-{version}.exe"
    return setup if setup.exists() else None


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


def _clear_read_only(function, path, _error):
    """rmtree helper: Windows refuses to delete a read-only file or folder (copied folders keep the flag)."""
    os.chmod(path, stat.S_IWRITE)
    function(path)


def remove_tree(path):
    shutil.rmtree(path, onexc=_clear_read_only) if sys.version_info >= (3, 12) else \
        shutil.rmtree(path, onerror=_clear_read_only)


def build(args, out):
    runtime = Path(args.python_runtime) if args.python_runtime else Path(sys.base_prefix)
    if out.exists():
        remove_tree(out)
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
    remove_tree(scratch)
    copy_web_output(ROOT / "web" / ".output", out / "app" / "web" / ".output")
    (out / "app" / "launcher").mkdir()
    for name in LAUNCHER_FILES:
        shutil.copy2(ROOT / "scripts" / name, out / "app" / "launcher" / name)
    write_icon(out / "app" / "launcher" / "arcade.ico")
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
    parser.add_argument("--version", default="1.0.0", help="version shown in Setup.exe and Settings > Apps")
    parser.add_argument("--no-installer", action="store_true", help="Windows: skip Setup.exe")
    parser.add_argument("--installer-only", action="store_true",
                        help="Windows: make Setup.exe from an already built bundle folder (audited again first)")
    args = parser.parse_args(argv)
    out = Path(args.dist) / bundle_name()
    if args.installer_only:
        if not (out / "bundle.json").exists():
            print(f"No built bundle in {out}: run the full build first.")
            return 1
        problems = audit(out)
        if problems:
            print("The bundle failed its audit:\n  " + "\n  ".join(problems[:20]))
            return 1
        setup = build_installer(out, args.version)
        print(f"Installer: {setup}" if setup else "No installer was made.")
        return 0 if setup else 1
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
    if WINDOWS and not args.no_installer:
        setup = build_installer(out, args.version)
        print(f"Installer: {setup}" if setup else "No installer was made (the folder and archive still are).")
    if not args.no_archive:
        print(f"Archive: {archive(out)}")
    print(f"Done: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
