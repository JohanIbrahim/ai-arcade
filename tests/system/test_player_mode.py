"""Player build (ARCADE_MODE=player): data folder, in-memory limits, reset-off without email, settings file."""
import json
import os
import subprocess
import sys
import urllib.error

import httpx
import pytest

from helpers.services import ROOT, Service, base_env, services_available, venv_python

sys.path.insert(0, str(ROOT / "scripts"))
import arcade_runner  # noqa: E402
import build_player  # noqa: E402
import player_settings  # noqa: E402

needs = pytest.mark.skipif(not services_available("gateway"), reason="gateway venv missing")


@pytest.fixture
def player_gateway(tmp_path):
    def start(**extra):
        service = Service("gateway", data_dir=tmp_path, ARCADE_MODE="player", ARCADE_DATA_DIR=tmp_path,
                          RATE_LIMIT_BACKEND="redis", REDIS_URL="redis://127.0.0.1:1/0", **extra)
        service.env.pop("DATABASE_URL", None)
        started.append(service.start())
        return service
    started = []
    yield start
    for service in started:
        service.stop()


# ---- the gateway in player mode ------------------------------------------------------------------------

@needs
def test_player_mode_uses_sqlite_in_the_data_folder_and_memory_limits(player_gateway, tmp_path):
    gateway = player_gateway()
    health = httpx.get(gateway.url + "/health", timeout=10).json()
    assert health["database"] is True and health["rate_limiter"] == {"backend": "memory", "available": True}
    assert (tmp_path / "gateway.db").exists()
    password = "Player-Horse-Battery-5"
    made = httpx.post(gateway.url + "/auth/register", json={"email": "p@example.com", "username": "player_one",
                                                            "password": password, "password_again": password})
    assert made.status_code == 201
    codes = [httpx.post(gateway.url + "/auth/login", json={"email": "p@example.com", "password": "Wrong-Pass-11"}
                        ).status_code for _ in range(6)]
    assert codes[-1] == 429, "the in-memory limiter still limits"


@needs
def test_without_email_password_reset_is_off(player_gateway):
    gateway = player_gateway()
    assert httpx.get(gateway.url + "/health", timeout=10).json()["password_reset"] is False
    reply = httpx.post(gateway.url + "/auth/forgot", json={"email": "p@example.com"}, timeout=10)
    assert reply.status_code == 503
    assert reply.json() == {"message": "Password reset is off because email is not configured.",
                            "code": "reset_disabled"}


@needs
def test_with_email_password_reset_is_on(player_gateway):
    gateway = player_gateway(SMTP_HOST="127.0.0.1", SMTP_PORT="1")
    assert httpx.get(gateway.url + "/health", timeout=10).json()["password_reset"] is True
    reply = httpx.post(gateway.url + "/auth/forgot", json={"email": "p@example.com"}, timeout=10)
    assert reply.status_code == 200 and "link" in reply.json()["message"].lower()


def test_login_page_says_reset_is_off():
    page = (ROOT / "web" / "app" / "pages" / "login.vue").read_text(encoding="utf-8")
    assert "Password reset is off" in page and "password_reset === false" in page


# ---- the settings file -------------------------------------------------------------------------------------

PROVIDER_CASES = {
    "openai": {"model": "gpt-4o-mini", "api_key": "k-openai-1"},
    "anthropic": {"model": "claude-3-5-haiku-latest", "api_key": "k-anthropic-1"},
    "google": {"model": "gemini-2.5-flash", "api_key": "k-google-1"},
    "openrouter": {"model": "openai/gpt-4o-mini", "api_key": "k-openrouter-1"},
    "ollama": {"model": "llama3.2", "api_key": ""},
    "custom": {"model": "my-model", "api_key": "k-custom-1", "base_url": "http://127.0.0.1:8080/v1"},
}


def test_settings_round_trip_and_stay_private(tmp_path):
    saved = player_settings.save(tmp_path, {"provider": "OpenAI", "model": " gpt-4o-mini ", "api_key": "k-1",
                                            "smtp_host": "", "unknown": "dropped"})
    assert saved["provider"] == "openai" and saved["model"] == "gpt-4o-mini" and "unknown" not in saved
    assert player_settings.load(tmp_path) == saved
    if os.name != "nt":
        assert oct((tmp_path / "player_settings.json").stat().st_mode & 0o777) == "0o600"
    assert player_settings.load(tmp_path / "nowhere") is None
    assert player_settings.as_env(None) == {"LLM_PROVIDER": "fake", "LLM_MODEL": "fake"}


def test_settings_problems_are_plain():
    assert player_settings.problems({"provider": "openai", "model": "gpt-4o-mini"}) == ["This provider needs an API key."]
    assert "bare model name" in player_settings.problems({"provider": "openai", "model": "openai/gpt-4o",
                                                          "api_key": "k"})[0]
    assert player_settings.problems({"provider": "custom", "model": "m"})[0].startswith("A custom provider needs")
    assert player_settings.problems({"provider": "ollama", "model": "llama3.2"}) == []
    assert player_settings.problems({"provider": "fake"}) == []
    mail = player_settings.problems({"provider": "fake", "smtp_host": "smtp.gmail.com"})
    assert mail and "app password" in mail[0]


ADAPTER_PROBES = {
    "mystery": "import llm; from arcade import llm_settings as s; v = s(); "
               "print(llm.provider_name(v['LLM_PROVIDER']), v['LLM_MODEL'], v['LLM_API_KEY'], v['LLM_BASE_URL'])",
    "kitchen": "import llm; from arcade import llm_settings as s; v = s(); "
               "print(llm.provider_prefix() + '/' + llm.model_name(), v['LLM_API_KEY'], v['LLM_BASE_URL'])",
    "quiz": "import llm; from arcade import llm_settings as s; v = s(); p = v['LLM_PROVIDER']; "
            "print(llm.LITELLM_PREFIX.get(p, p) + '/' + llm.model_name(), v['LLM_API_KEY'], v['LLM_BASE_URL'])",
}
EXPECTED = {
    "mystery": {"openai": "openai", "anthropic": "anthropic", "google": "google_genai", "openrouter": "openai",
                "ollama": "ollama", "custom": "openai"},
    "kitchen": {"openai": "openai", "anthropic": "anthropic", "google": "gemini", "openrouter": "openrouter",
                "ollama": "ollama", "custom": "openai"},
    "quiz": {"openai": "openai", "anthropic": "anthropic", "google": "gemini", "openrouter": "openrouter",
             "ollama": "ollama", "custom": "openai"},
}


@pytest.mark.parametrize("game", ["mystery", "kitchen", "quiz"])
def test_settings_reach_every_framework(game, tmp_path):
    if not services_available(game):
        pytest.skip(f"{game} venv missing")
    lines = []
    for provider, values in PROVIDER_CASES.items():
        saved = player_settings.save(tmp_path / provider, {"provider": provider, **values})
        env = base_env(tmp_path, ARCADE_MODE="player", **player_settings.as_env(player_settings.load(tmp_path / provider)))
        env.pop("LLM_PROVIDER_OVERRIDE", None)
        lines.append((provider, saved))
        probe = subprocess.run([str(venv_python(game)), "-c", ADAPTER_PROBES[game]], cwd=ROOT / game, env=env,
                               capture_output=True, text=True, timeout=180)
        assert probe.returncode == 0, probe.stderr[-1500:]
        words = probe.stdout.strip().splitlines()[-1].split(" ")
        prefix = EXPECTED[game][provider]
        if game == "mystery":
            assert words[0] == prefix and words[1] == values["model"]
        else:
            assert words[0] == f"{prefix}/{values['model']}"
        assert values["api_key"] in words, f"{game} {provider}: key not passed through"
        assert saved["base_url"] in words or not saved["base_url"]


# ---- Test Key -------------------------------------------------------------------------------------------------

def test_test_key_builds_the_right_request_for_each_provider():
    url, body, headers = player_settings.test_request({"provider": "anthropic", "model": "m", "api_key": "k"})
    assert url == "https://api.anthropic.com/v1/messages" and headers["x-api-key"] == "k" and body["max_tokens"] == 1
    url, _, headers = player_settings.test_request({"provider": "google", "model": "gemini-2.5-flash", "api_key": "k"})
    assert "generativelanguage.googleapis.com" in url and headers["x-goog-api-key"] == "k"
    url, _, headers = player_settings.test_request({"provider": "openai", "model": "m", "api_key": "k"})
    assert url == "https://api.openai.com/v1/chat/completions" and headers["authorization"] == "Bearer k"
    url, _, _ = player_settings.test_request({"provider": "openrouter", "model": "a/b", "api_key": "k"})
    assert url == "https://openrouter.ai/api/v1/chat/completions"
    url, _, headers = player_settings.test_request({"provider": "ollama", "model": "llama3.2"})
    assert url == "http://127.0.0.1:11434/v1/chat/completions" and "authorization" not in headers
    url, _, _ = player_settings.test_request({"provider": "custom", "model": "m", "base_url": "http://h:9/v1/"})
    assert url == "http://h:9/v1/chat/completions"


def test_test_key_reports_success_and_exact_errors():
    sent = []
    ok, message = player_settings.test_key({"provider": "openai", "model": "gpt-4o-mini", "api_key": "k"},
                                           post=lambda *call: sent.append(call) or {})
    assert ok and message == "Connection verified!" and sent

    def refuse(url, body, headers):
        raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
    ok, message = player_settings.test_key({"provider": "openai", "model": "gpt-4o-mini", "api_key": "bad"},
                                           post=refuse)
    assert not ok and "HTTP 401" in message and "Check the API key" in message

    def offline(url, body, headers):
        raise urllib.error.URLError("no route")
    ok, message = player_settings.test_key({"provider": "ollama", "model": "llama3.2"}, post=offline)
    assert not ok and "Cannot reach the server" in message
    assert player_settings.test_key({"provider": "fake"}) == (True, "The practice model needs no key. Connection verified!")
    assert player_settings.test_key({"provider": "openai", "model": "gpt-4o-mini"})[0] is False


def _http_400(url, message):
    import io
    body = io.BytesIO(json.dumps({"error": {"message": message}}).encode())
    return urllib.error.HTTPError(url, 400, "Bad Request", {}, body)


def test_test_key_uses_max_completion_tokens_for_openai():
    # Newer OpenAI models answer HTTP 400 "Unsupported parameter: 'max_tokens'"; the test must not send it.
    _, body, _ = player_settings.test_request({"provider": "openai", "model": "gpt-6-luna", "api_key": "k"})
    assert "max_tokens" not in body and body["max_completion_tokens"] == player_settings.OPENAI_TEST_TOKENS
    _, body, _ = player_settings.test_request({"provider": "openrouter", "model": "a/b", "api_key": "k"})
    assert body["max_tokens"] == 1


def test_test_key_retries_once_when_a_server_asks_for_max_completion_tokens():
    sent = []

    def picky(url, body, headers):
        sent.append(body)
        if "max_tokens" in body:
            raise _http_400(url, "Unsupported parameter: 'max_tokens' is not supported with this model. "
                                 "Use 'max_completion_tokens' instead.")
        return {}
    ok, message = player_settings.test_key({"provider": "openrouter", "model": "openai/x", "api_key": "k"}, post=picky)
    assert ok and message == "Connection verified!" and len(sent) == 2 and "max_completion_tokens" in sent[1]


def test_test_key_counts_a_token_limit_stop_as_connected():
    def stopped(url, body, headers):
        raise _http_400(url, "Could not finish the message because max_tokens or model output limit was reached.")
    ok, _ = player_settings.test_key({"provider": "openai", "model": "gpt-6-luna", "api_key": "k"}, post=stopped)
    assert ok


# ---- the launcher's layout and the bundle -----------------------------------------------------------------------

def test_bundle_layout_is_detected(tmp_path):
    (tmp_path / "app" / "launcher").mkdir(parents=True)
    (tmp_path / "bundle.json").write_text(json.dumps({"python": "runtime/python/python.exe",
                                                      "node": "runtime/node/node.exe", "app": "app"}))
    layout = arcade_runner.Layout.detect(tmp_path / "app" / "launcher" / "player_launcher.py")
    assert layout.bundle and layout.python("quiz") == tmp_path / "runtime/python/python.exe"
    assert str(tmp_path / "app" / "quiz" / "_deps") in layout.pythonpath("quiz")
    names = {name: command for name, command, _ in arcade_runner.commands("built", layout)}
    assert names["web"][1].endswith(os.path.join("app", "web", ".output", "server", "index.mjs"))
    assert arcade_runner.Layout.detect().bundle is None


def test_player_data_folder_is_outside_the_install():
    folder = player_settings.default_data_dir()
    assert ROOT not in folder.parents or os.environ.get("ARCADE_DATA_DIR")
    assert folder.name in ("AIArcade", "ai-arcade") or os.environ.get("ARCADE_DATA_DIR")


def test_dry_run_build_plan():
    args = ["--dry-run"] + (["--skip-web-build"] if (ROOT / "web" / ".output").exists() else [])
    finished = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_player.py"), *args], cwd=ROOT,
                              capture_output=True, text=True, timeout=120)
    assert finished.returncode == 0, finished.stdout
    assert "Dry run" in finished.stdout and "audit" in finished.stdout
    assert not (ROOT / "dist").exists() or not any((ROOT / "dist").iterdir())


def test_audit_catches_anything_that_must_not_ship(tmp_path):
    (tmp_path / "app" / "gateway").mkdir(parents=True)
    (tmp_path / "app" / "gateway" / "main.py").write_text("print('ok')\n")
    assert build_player.audit(tmp_path) == []
    (tmp_path / ".env").write_text("LLM_API_KEY=x\n")
    (tmp_path / "app" / "gateway" / "gateway.db").write_bytes(b"")
    (tmp_path / "app" / "player_settings.json").write_text("{}")
    (tmp_path / "app" / "gateway" / "keys.py").write_text('K = "sk-proj-' + "A" * 24 + '"\n')
    (tmp_path / "app" / "tests").mkdir()
    found = " ".join(build_player.audit(tmp_path))
    for needle in (".env", "gateway.db", "player_settings.json", "keys.py", "app/tests/"):
        assert needle in found


def test_audit_allows_public_certificates_in_packages_only(tmp_path):
    deps = tmp_path / "app" / "quiz" / "_deps"
    (deps / "botocore").mkdir(parents=True)
    (deps / "botocore" / "cacert.pem").write_text("-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n")
    (deps / "tpl").mkdir()
    (deps / "tpl" / ".env.example").write_text("OPENAI_API_KEY=\n")
    assert build_player.audit(tmp_path) == []
    (deps / "evil").mkdir()
    (deps / "evil" / "server.pem").write_text("-----BEGIN " + "PRIVATE KEY-----\nAAAA\n")
    (tmp_path / "app" / ".env.example").write_text("X=\n")
    found = " ".join(build_player.audit(tmp_path))
    assert "evil/server.pem" in found and "app/.env.example" in found


def test_web_output_keeps_the_server_node_modules(tmp_path):
    source = tmp_path / "src"
    (source / "server" / "node_modules" / "vue").mkdir(parents=True)
    (source / "server" / "node_modules" / "vue" / "index.mjs").write_text("export default {}\n")
    (source / "server" / "index.mjs").write_text("import 'vue'\n")
    (source / "server" / "stray.db").write_bytes(b"")
    build_player.copy_web_output(source, tmp_path / "out")
    assert (tmp_path / "out" / "server" / "node_modules" / "vue" / "index.mjs").exists()
    assert not (tmp_path / "out" / "server" / "stray.db").exists()


# ---- the Windows installer (Setup.exe) ---------------------------------------------------------------------------

def test_icon_is_a_valid_ico_of_png_images(tmp_path):
    import struct
    data = build_player.write_icon(tmp_path / "arcade.ico").read_bytes()
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    assert (reserved, kind, count) == (0, 1, 4)
    for number in range(count):
        width, _, _, _, _, bits, size, offset = struct.unpack("<BBBBHHII", data[6 + 16 * number:22 + 16 * number])
        assert bits == 32 and data[offset:offset + 8] == b"\x89PNG\r\n\x1a\n" and offset + size <= len(data)


def test_installer_script_is_per_user_and_keeps_player_data():
    iss = build_player.ISS.read_text(encoding="utf-8")
    assert "PrivilegesRequired=lowest" in iss
    assert r"DefaultDirName={localappdata}\Programs\{#AppName}" in iss
    assert "pythonw.exe" in iss and r"app\launcher\player_launcher.py" in iss
    assert "{autoprograms}" in iss and "desktopicon" in iss
    uninstall = iss.split("[UninstallDelete]", 1)[1]
    assert "AIArcade" not in uninstall and "{localappdata}" not in uninstall
    stop = [line for line in iss.splitlines() if "Stop-Process" in line][0]
    assert r"$_.Path -like '{app}\*'" in stop
    sources = [line for line in iss.splitlines() if line.startswith("Source:")]
    assert sources == [r'Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs']


def test_installer_only_needs_a_built_bundle(tmp_path, capsys):
    assert build_player.main(["--installer-only", "--dist", str(tmp_path)]) == 1
    assert "No built bundle" in capsys.readouterr().out


def test_installer_only_refuses_a_bundle_that_fails_the_audit(tmp_path, capsys):
    out = tmp_path / build_player.bundle_name()
    (out / "app").mkdir(parents=True)
    (out / "bundle.json").write_text("{}")
    (out / ".env").write_text("LLM_API_KEY=x\n")
    assert build_player.main(["--installer-only", "--dist", str(tmp_path)]) == 1
    assert "failed its audit" in capsys.readouterr().out


def test_dry_run_lists_the_installer_step_on_windows(tmp_path, capsys):
    build_player.main(["--dry-run", "--skip-web-build", "--dist", str(tmp_path), "--version", "2.3.4"])
    out = capsys.readouterr().out
    if build_player.WINDOWS:
        assert "AI-Arcade-Setup-2.3.4.exe" in out
    build_player.main(["--dry-run", "--skip-web-build", "--no-installer", "--dist", str(tmp_path)])
    assert "AI-Arcade-Setup" not in capsys.readouterr().out


def test_rebuild_can_remove_a_read_only_folder(tmp_path):
    # Copied data folders keep a read-only flag; Windows then refuses to delete them and a rebuild stopped part-way.
    folder = tmp_path / "bundle" / "app" / "mystery" / "data" / "case_files"
    folder.mkdir(parents=True)
    (folder / "file.txt").write_text("x", encoding="utf-8")
    os.chmod(folder / "file.txt", 0o444)
    os.chmod(folder, 0o555)
    build_player.remove_tree(tmp_path / "bundle")
    assert not (tmp_path / "bundle").exists()


# ---- the installed launcher: no console windows, and leftovers from a crashed run are tidied ---------------

def test_launch_never_opens_a_console_window_on_windows(monkeypatch, tmp_path):
    # The Player launcher runs under pythonw.exe; a child started without CREATE_NO_WINDOW got its own terminal.
    seen = []

    class FakeProcess:
        pid = 4242

    def fake_popen(command, **kwargs):
        seen.append(kwargs)
        return FakeProcess()

    monkeypatch.setattr(arcade_runner, "WINDOWS", True)
    monkeypatch.setattr(arcade_runner, "NO_WINDOW", 0x08000000)
    monkeypatch.setattr(arcade_runner.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(arcade_runner.subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200, raising=False)
    for detach in (False, True):
        seen.clear()
        arcade_runner.launch({}, tmp_path / "logs", detach=detach)
        assert len(seen) == 5 and all(kwargs["creationflags"] & 0x08000000 for kwargs in seen)


def test_pid_alive_runs_no_other_program(monkeypatch):
    # It used to run `tasklist` every second, which opened a terminal tab each time from the windowless launcher.
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        def refuse(*args, **kwargs):
            raise AssertionError("pid_alive must not start a program")
        monkeypatch.setattr(arcade_runner.subprocess, "run", refuse)
        monkeypatch.setattr(arcade_runner.subprocess, "Popen", refuse)
        assert arcade_runner.pid_alive(os.getpid()) is True
        assert arcade_runner.pid_alive(child.pid) is True
        assert arcade_runner.process_path(child.pid) is not None
    finally:
        child.kill()
        child.wait()
    assert arcade_runner.pid_alive(child.pid) is False


def _sleeper():
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])


def test_a_new_start_stops_servers_left_by_a_crashed_run(tmp_path):
    import player_launcher

    child = _sleeper()
    try:
        layout = arcade_runner.Layout(tmp_path, {"python": sys.executable, "node": sys.executable, "app": "app"})
        arcade = player_launcher.Arcade(tmp_path, layout=layout)
        (tmp_path / player_launcher.RUNNING_FILE).write_text(json.dumps({"gateway": child.pid}))
        assert arcade.stop_leftovers() == ["gateway"]
        child.wait(timeout=20)
        assert not (tmp_path / player_launcher.RUNNING_FILE).exists()
    finally:
        child.kill()


def test_leftover_tidy_up_never_stops_another_program(tmp_path):
    import player_launcher

    child = _sleeper()
    try:
        other = tmp_path / "runtime" / "python" / "python.exe"
        layout = arcade_runner.Layout(tmp_path, {"python": str(other), "node": str(other), "app": "app"})
        arcade = player_launcher.Arcade(tmp_path, layout=layout)
        (tmp_path / player_launcher.RUNNING_FILE).write_text(json.dumps({"gateway": child.pid}))
        assert arcade.stop_leftovers() == []
        assert child.poll() is None
    finally:
        child.kill()
        child.wait()