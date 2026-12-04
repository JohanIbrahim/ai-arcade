"""Start real service processes (each in its own venv) for system and attack tests."""
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
TEST_SECRET = "test-internal-secret-0123456789abcdef"
TEST_JWT = "test-jwt-secret-0123456789abcdef0123456789abcdef"


def venv_python(folder):
    windows = ROOT / folder / ".venv" / "Scripts" / "python.exe"
    return windows if windows.exists() else ROOT / folder / ".venv" / "bin" / "python"


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def base_env(data_dir, **extra):
    env = {key: value for key, value in os.environ.items() if not key.startswith(("LLM_", "FAKE_"))}
    env.update({
        "PYTHONPATH": os.pathsep.join([".", str(ROOT / "shared"), str(ROOT / "harness")]),
        "LLM_PROVIDER": "fake", "LLM_MODEL": "fake", "INTERNAL_SECRET": TEST_SECRET, "JWT_SECRET": TEST_JWT,
        "ARCADE_DATA_DIR": str(data_dir), "RATE_LIMIT_BACKEND": "memory", "PYTHONIOENCODING": "utf-8",
        "COOKIE_SECURE": "never", "ARCADE_NO_DOTENV": "1",
    })
    for name in ("GATEWAY_URL", "CALL_LOG_PATH", "GAMES_DATABASE_URL", "DATABASE_URL", "REDIS_URL", "LOG_DIR",
                 "TRACE_ENDPOINT", "SMTP_HOST"):
        env.pop(name, None)
    env.update({key: str(value) for key, value in extra.items()})
    return env


class Service:
    def __init__(self, folder, port=None, data_dir=None, **env):
        self.folder = folder
        self.port = port or free_port()
        self.data_dir = Path(data_dir or tempfile.mkdtemp(prefix=f"arcade_{folder}_system_"))
        env.setdefault("SERVICE_NAME", folder)
        self.env = base_env(self.data_dir, **env)
        self.url = f"http://127.0.0.1:{self.port}"
        self.process = None
        self.log = None

    def start(self, timeout=90):
        python = venv_python(self.folder)
        if not python.exists():
            raise RuntimeError(f"{self.folder}/.venv is missing: run python scripts/setup.py")
        self.log = open(self.data_dir / f"{self.folder}.out", "w", encoding="utf-8")
        self.process = subprocess.Popen(
            [str(python), "-m", "uvicorn", "main:app", "--no-proxy-headers", "--host", "127.0.0.1", "--port", str(self.port)],
            cwd=ROOT / self.folder, env=self.env, stdout=self.log, stderr=subprocess.STDOUT)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError(f"{self.folder} exited early; see {self.data_dir}")
            try:
                if httpx.get(self.url + "/health", timeout=10).status_code == 200:
                    return self
            except httpx.HTTPError:
                pass
            time.sleep(0.3)
        self.stop()
        raise RuntimeError(f"{self.folder} did not start in {timeout}s")

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(10)
            except subprocess.TimeoutExpired:
                self.process.kill()
        if self.log:
            self.log.close()

    def headers(self, player="TQ-SYSTEM01"):
        return {"x-internal-secret": TEST_SECRET, "x-player-id": player}

    def client(self, timeout=60):
        return httpx.Client(base_url=self.url, timeout=timeout)

    def prompts(self):
        reply = httpx.get(self.url + "/internal/prompts", headers={"x-internal-secret": TEST_SECRET}, timeout=10)
        reply.raise_for_status()
        return [item["prompt"] for item in reply.json()["prompts"]], reply.json()["prompts"]


def services_available(*folders):
    return all(venv_python(folder).exists() for folder in folders)


def add_paths():
    for folder in ("shared", "harness", "tests"):
        path = str(ROOT / folder)
        if path not in sys.path:
            sys.path.insert(0, path)
