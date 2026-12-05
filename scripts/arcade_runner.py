"""Shared by scripts/start.py, scripts/stop.py and scripts/player_launcher.py: how to run the arcade natively.

Only the Python standard library, so it works before any virtualenv exists.
- SERVICES: the five processes, their ports and how each one is started.
- service_env(): the settings every process gets (addresses, data folders, proxies, mode).
- launch()/wait_healthy()/stop_pids(): start, check and stop the processes, with the PIDs in .arcade_pids.json.
"""
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PID_FILE = ROOT / ".arcade_pids.json"
WINDOWS = os.name == "nt"
PORTS = {"gateway": 8300, "mystery": 8301, "kitchen": 8302, "quiz": 8303, "web": 3100}
GAMES = ("mystery", "kitchen", "quiz")
PYTHON_SERVICES = ("mystery", "kitchen", "quiz", "gateway")
HOST = "127.0.0.1"
WEB_URL = f"http://localhost:{PORTS['web']}"
NUXI = ROOT / "web" / "node_modules" / "@nuxt" / "cli" / "bin" / "nuxi.mjs"
WEB_SERVER = ROOT / "web" / ".output" / "server" / "index.mjs"
SECRET_NAMES = ("JWT_SECRET", "INTERNAL_SECRET")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Windows: start a console program without a window
STILL_ACTIVE = 259


def venv_python(folder):
    base = ROOT / folder / ".venv"
    return base / "Scripts" / "python.exe" if WINDOWS else base / "bin" / "python"


class Layout:
    """Where the code, the Pythons and node are: a developer checkout (one venv per service) or an installed
    Player bundle (bundle.json next to app/: one bundled Python, each service with its own _deps folder)."""

    def __init__(self, root=ROOT, bundle=None):
        self.root = Path(root)
        self.bundle = bundle

    @classmethod
    def detect(cls, start=None):
        here = Path(start or __file__).resolve()
        for folder in (here.parent, *here.parents):
            if (folder / "bundle.json").exists():
                return cls(folder, json.loads((folder / "bundle.json").read_text(encoding="utf-8")))
        return cls()

    def app(self, *parts):
        return self.root.joinpath(self.bundle["app"], *parts) if self.bundle else self.root.joinpath(*parts)

    def python(self, service):
        return self.root / self.bundle["python"] if self.bundle else venv_python(service)

    def pythonpath(self, service):
        folders = [self.app(service)]
        if self.bundle:
            folders.append(self.app(service, "_deps"))
        folders += [self.app("shared"), self.app("harness")]
        return os.pathsep.join(str(folder) for folder in folders)

    def node(self):
        return str(self.root / self.bundle["node"]) if self.bundle else (shutil.which("node") or "node")

    def web_server(self):
        return self.app("web", ".output", "server", "index.mjs")


def read_env_names(path):
    """Values from a KEY=VALUE file (the developer's .env). Used only to build the child environment;
    nothing from it is printed."""
    values = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip().strip('"').strip("'")
        if value:
            values[key.strip()] = value
    return values


def dev_secrets(folder):
    """Secrets for native developer runs when .env has none: made once, kept in the git-ignored data folder."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "dev_secrets.env"
    values = read_env_names(path)
    missing = [name for name in SECRET_NAMES if name not in values]
    if missing:
        for name in missing:
            values[name] = secrets.token_hex(32)
        path.write_text("".join(f"{name}={values[name]}\n" for name in SECRET_NAMES), encoding="utf-8")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return values


def service_env(mode, data_dir, overrides=None, https=False):
    """The environment every process gets. `overrides` are the developer's .env or the player's settings."""
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update(overrides or {})
    if not all(env.get(name) for name in SECRET_NAMES):
        for name, value in dev_secrets(data_dir).items():
            if not env.get(name):
                env[name] = value
    env.setdefault("LLM_PROVIDER", "fake")
    env.setdefault("LLM_MODEL", "fake")
    env.update({
        "ARCADE_MODE": mode,
        "ARCADE_DATA_DIR": str(data_dir),
        "ARCADE_BIND_HOST": HOST,
        "PYTHONPATH": os.pathsep.join([".", str(ROOT / "shared"), str(ROOT / "harness")]),
        "PYTHONIOENCODING": "utf-8",
        "GATEWAY_URL": f"http://{HOST}:{PORTS['gateway']}",
        "MYSTERY_URL": f"http://{HOST}:{PORTS['mystery']}",
        "KITCHEN_URL": f"http://{HOST}:{PORTS['kitchen']}",
        "QUIZ_URL": f"http://{HOST}:{PORTS['quiz']}",
        "NUXT_GATEWAY_URL": f"http://{HOST}:{PORTS['gateway']}",
        # The gateway trusts X-Forwarded-For only from the web server on this computer.
        "TRUSTED_PROXIES": "127.0.0.1,::1",
        # The web server trusts it only from a local Caddy (https mode); otherwise from nobody.
        "NUXT_TRUSTED_PROXIES": "127.0.0.1,::1" if https else "",
        "COOKIE_SECURE": env.get("COOKIE_SECURE") or "auto",
        "LOG_DIR": env.get("LOG_DIR") or str(data_dir / "logs"),
        "CALL_LOG_PATH": env.get("CALL_LOG_PATH") or str(data_dir / "calls.jsonl"),
        "SITE_URL": env.get("SITE_URL") or ("https://arcade.localhost" if https else WEB_URL),
    })
    env.setdefault("DATABASE_URL", f"sqlite:///{(data_dir / 'gateway.db').as_posix()}")
    if mode == "player" or not env.get("REDIS_URL"):
        env["RATE_LIMIT_BACKEND"] = "memory"
    if mode == "player":
        env["FAKE_LEAKY"] = "0"
    return env


def commands(web="built", layout=None):
    """How each process is started: (name, command, working folder)."""
    layout = layout or Layout()
    result = []
    for name in PYTHON_SERVICES:
        uvicorn = ["main:app", "--no-proxy-headers", "--host", HOST, "--port", str(PORTS[name])]
        if layout.bundle:
            # service_boot.py reads the _deps folder's .pth files (pywin32 needs them); see that file.
            start = [str(layout.app("launcher", "service_boot.py")), str(layout.app(name, "_deps"))]
        else:
            start = ["-m", "uvicorn"]
        result.append((name, [str(layout.python(name)), *start, *uvicorn], layout.app(name)))
    node = layout.node()
    if web == "dev" and not layout.bundle:
        result.append(("web", [node, str(NUXI), "dev", "--port", str(PORTS["web"]), "--host", HOST], ROOT / "web"))
    else:
        result.append(("web", [node, str(layout.web_server())], layout.app("web")))
    return result


def web_env(env):
    child = dict(env)
    child.update({"HOST": HOST, "PORT": str(PORTS["web"]), "NITRO_HOST": HOST, "NITRO_PORT": str(PORTS["web"])})
    return child


def port_in_use(port, host=None):
    import socket

    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host or HOST, port)) == 0


def launch(env, log_dir, web="built", detach=True, layout=None):
    """Start every process. Returns {name: pid}."""
    layout = layout or Layout()
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    pids = {}
    flags = {}
    if WINDOWS:
        # Always without a console window: the Player launcher runs under pythonw.exe (no console), and Windows
        # would otherwise open a terminal window or tab for every python.exe and node.exe it starts.
        flags["creationflags"] = NO_WINDOW | (subprocess.CREATE_NEW_PROCESS_GROUP if detach else 0)
    elif detach:
        flags["start_new_session"] = True
    for name, command, folder in commands(web, layout):
        child_env = web_env(env) if name == "web" else dict(env, SERVICE_NAME=name, PYTHONPATH=layout.pythonpath(name))
        if layout.bundle:
            child_env["PYTHONNOUSERSITE"] = "1"  # only the bundled packages, never the player's own
        out = open(log_dir / f"{name}.out", "a", encoding="utf-8")
        process = subprocess.Popen(command, cwd=folder, env=child_env, stdout=out, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, **flags)
        out.close()
        pids[name] = process.pid
    return pids


def get_json(url, timeout=5):
    with urllib.request.urlopen(url, timeout=timeout) as reply:
        return json.loads(reply.read().decode("utf-8"))


def health():
    """The gateway's health as the web page sees it, or None while it is not up."""
    try:
        return get_json(f"http://{HOST}:{PORTS['web']}/api/health")
    except (urllib.error.URLError, OSError, ValueError):
        return None


def all_healthy(state):
    return bool(state) and state.get("status") == "ok" and all(
        (state.get("games") or {}).get(game, {}).get("available") for game in GAMES)


def wait_healthy(timeout=180, alive=None):
    deadline = time.time() + timeout
    state = None
    while time.time() < deadline:
        state = health()
        if all_healthy(state):
            return state
        if alive and not alive():
            return state
        time.sleep(1)
    return state


def save_pids(pids, mode, data_dir):
    PID_FILE.write_text(json.dumps({"mode": mode, "data_dir": str(data_dir), "started": time.time(),
                                    "pids": pids}, indent=2), encoding="utf-8")


def load_pids():
    if not PID_FILE.exists():
        return {}
    try:
        return json.loads(PID_FILE.read_text(encoding="utf-8"))
    except ValueError:
        return {}


def _kernel32():
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD))
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    return ctypes, wintypes, kernel32


def pid_alive(pid):
    """Is the process still running? On Windows this asks the system directly: running `tasklist` from the
    windowless Player launcher opened a terminal tab on every check."""
    if WINDOWS:
        ctypes, wintypes, kernel32 = _kernel32()
        handle = kernel32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5  # access denied: it exists but belongs to someone else
        try:
            code = wintypes.DWORD()
            return bool(kernel32.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def process_path(pid):
    """The program file a running process was started from, or None."""
    if WINDOWS:
        ctypes, wintypes, kernel32 = _kernel32()
        handle = kernel32.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return None
        try:
            size = wintypes.DWORD(32768)
            buffer = ctypes.create_unicode_buffer(size.value)
            if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return None
            return Path(buffer.value)
        finally:
            kernel32.CloseHandle(handle)
    try:
        return Path(os.readlink(f"/proc/{int(pid)}/exe"))
    except OSError:
        return None


def stop_pid(pid, grace=8):
    if not pid_alive(pid):
        return False
    if WINDOWS:
        subprocess.run(["taskkill", "/PID", str(pid), "/T"], capture_output=True, creationflags=NO_WINDOW)
        deadline = time.time() + grace
        while time.time() < deadline and pid_alive(pid):
            time.sleep(0.3)
        if pid_alive(pid):
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=NO_WINDOW)
        return True
    try:
        os.killpg(pid, signal.SIGTERM)
    except OSError:
        os.kill(pid, signal.SIGTERM)
    deadline = time.time() + grace
    while time.time() < deadline and pid_alive(pid):
        time.sleep(0.3)
    if pid_alive(pid):
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass
    return True


def stop_pids(pids):
    """Stop the web server first, then the gateway, then the games. Returns the names that were running."""
    order = ["web", "gateway", *GAMES]
    stopped = []
    for name in sorted(pids, key=lambda item: order.index(item) if item in order else len(order)):
        if stop_pid(int(pids[name])):
            stopped.append(name)
    return stopped
