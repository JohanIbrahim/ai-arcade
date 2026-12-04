"""Static checks on the container setup (brief 10.1): the checker's rules, without needing Docker."""
import importlib.util
import re
import shutil
import subprocess

import pytest

from helpers.services import ROOT

COMPOSE = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
COMPOSE_CODE = "\n".join(line.split(" #")[0] for line in COMPOSE.splitlines() if not line.lstrip().startswith("#"))
CADDY = (ROOT / "Caddyfile").read_text(encoding="utf-8")
DOCKERIGNORE = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()


def load_make_secrets():
    spec = importlib.util.spec_from_file_location("make_secrets", ROOT / "docker" / "make_secrets.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_make_secrets_creates_once_and_keeps(tmp_path):
    make = load_make_secrets()
    assert make.main(tmp_path) == 0
    first = (tmp_path / "generated.env").read_text(encoding="utf-8")
    values = dict(line.split("=", 1) for line in first.splitlines())
    assert set(values) == {"JWT_SECRET", "INTERNAL_SECRET", "POSTGRES_PASSWORD"}
    assert all(re.fullmatch(r"[0-9a-f]{64}", value) for value in values.values())
    assert len(set(values.values())) == 3
    assert (tmp_path / "postgres_password").read_text(encoding="utf-8") == values["POSTGRES_PASSWORD"]
    make.main(tmp_path)
    assert (tmp_path / "generated.env").read_text(encoding="utf-8") == first


def test_make_secrets_fills_only_what_is_missing(tmp_path):
    (tmp_path / "generated.env").write_text("JWT_SECRET=" + "a" * 64 + "\n", encoding="utf-8")
    load_make_secrets().main(tmp_path)
    text = (tmp_path / "generated.env").read_text(encoding="utf-8")
    assert "JWT_SECRET=" + "a" * 64 in text and "INTERNAL_SECRET=" in text


def test_compose_forbidden_settings():
    for forbidden in ("privileged", "network_mode", "docker.sock", "pid: host", "ipc: host", "/var/run"):
        assert forbidden not in COMPOSE_CODE
    host_mounts = re.findall(r"^\s+- (\.{0,2}/[^:]+):", COMPOSE_CODE, re.M)
    assert host_mounts == ["./Caddyfile"]


def test_published_ports_are_loopback_only():
    published = re.findall(r'^\s+- "([^"]+:\d+)"$', COMPOSE, re.M)
    assert published and all(port.startswith("127.0.0.1:") for port in published)
    assert "127.0.0.1:3100:3100" in published


def test_practice_model_is_the_default():
    assert "LLM_PROVIDER: ${LLM_PROVIDER:-fake}" in COMPOSE and "LLM_MODEL: ${LLM_MODEL:-fake}" in COMPOSE
    assert "env_file" not in COMPOSE


def test_caddy_is_pinned_and_only_proxies():
    version = re.search(r"image: caddy:(\d+)\.(\d+)\.(\d+)", COMPOSE)
    assert version and tuple(map(int, version.groups())) >= (2, 11, 9)
    assert "reverse_proxy" in CADDY
    for directive in ("file_server", "php_fastcgi", "rewrite", "root "):
        assert directive not in CADDY
    assert 'Strict-Transport-Security "max-age=31536000; includeSubDomains"' in CADDY
    assert 'X-Frame-Options "DENY"' in CADDY and 'X-Content-Type-Options "nosniff"' in CADDY


@pytest.mark.parametrize("path", ["Dockerfile", "web/Dockerfile"])
def test_images_run_as_non_root(path):
    text = (ROOT / path).read_text(encoding="utf-8")
    users = re.findall(r"^USER (\S+)", text, re.M)
    assert users and users[-1] not in ("root", "0")


def test_secrets_never_go_into_an_image():
    for pattern in (".env", ".env.*", "**/.env", "*.pem", "*.key", "*.db", "**/.venv", "**/node_modules", "reference"):
        assert pattern in DOCKERIGNORE
    web = (ROOT / "web" / ".dockerignore").read_text(encoding="utf-8").split()
    assert ".env" in web and "node_modules" in web


def test_container_scripts_keep_lf_endings():
    for path in ("docker/entrypoint.sh", "Dockerfile", "web/Dockerfile", "Caddyfile", "docker-compose.yml"):
        assert b"\r\n" not in (ROOT / path).read_bytes(), path


@pytest.mark.skipif(not shutil.which("docker"), reason="docker not installed")
def test_compose_config_is_valid_without_env(tmp_path):
    empty = tmp_path / "empty.env"
    empty.write_text("", encoding="utf-8")
    checked = subprocess.run(["docker", "compose", "--env-file", str(empty), "config", "--quiet"],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert checked.returncode == 0, checked.stderr
