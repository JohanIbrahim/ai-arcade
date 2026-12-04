"""The repo tooling in scripts/: secret scan, self-check, runner settings and the attack list."""
import csv
import json
import subprocess
import sys

import pytest

from helpers.services import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
import arcade_runner  # noqa: E402
import run_attacks  # noqa: E402
import scan_secrets  # noqa: E402
import selfcheck  # noqa: E402

REALISTIC = "sk-proj-" + "Q9w8E7r6T5y4U3i2O1p0aSdFgHjKlZxCvB"   # shaped like a key, but made up here


# ---- scan_secrets -----------------------------------------------------------------------------------

def test_scanner_finds_key_shapes_and_masks_them():
    marker = "-----BEGIN " + "PRIVATE KEY-----"
    found = scan_secrets.scan_text(f'key = "{REALISTIC}"\n{marker}', "app/settings.py")
    assert any("OpenAI-style key" in item for item in found) and any("private key" in item for item in found)
    assert all(REALISTIC not in item for item in found)
    assert scan_secrets.scan_text('JWT_SECRET = "a8f0c2d9e7b6a5f4e3d2"', "gateway/config.py")


def test_scanner_ignores_placeholders_and_test_passwords():
    assert not scan_secrets.scan_text('LLM_API_KEY = "sk-fake-abcdefghijklmnopqrstu"', "app.py")
    assert not scan_secrets.scan_text('PASSWORD = "Correct-Horse-Battery-42"', "tests/system/test_x.py")
    assert not scan_secrets.scan_text("api_key: ${LLM_API_KEY}", "docker-compose.yml")


@pytest.fixture
def scratch_repo(tmp_path, monkeypatch):
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q")
    git("config", "user.email", "scan@example.com")
    git("config", "user.name", "scan")
    (tmp_path / ".env.example").write_text("LLM_API_KEY=\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("print('hello')\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", "start")
    monkeypatch.setattr(scan_secrets, "ROOT", tmp_path)
    return tmp_path, git


def test_clean_repo_passes(scratch_repo):
    assert scan_secrets.main([]) == 0


def test_committed_env_and_key_fail_even_after_deleting(scratch_repo, capsys):
    folder, git = scratch_repo
    (folder / ".env").write_text("LLM_API_KEY=x\n", encoding="utf-8")
    (folder / "config.py").write_text(f'KEY = "{REALISTIC}"\n', encoding="utf-8")
    git("add", "-A", "-f")
    git("commit", "-qm", "oops")
    git("rm", "-q", ".env", "config.py")
    git("commit", "-qm", "remove")
    assert scan_secrets.main(["--no-history"]) == 0
    assert scan_secrets.main([]) == 1
    output = capsys.readouterr().out
    assert ".env was committed" in output and "OpenAI-style key" in output and REALISTIC not in output


def test_env_example_with_a_value_fails(scratch_repo):
    folder, _ = scratch_repo
    (folder / ".env.example").write_text("LLM_API_KEY=abc\n", encoding="utf-8")
    assert scan_secrets.main(["--no-history"]) == 1


def test_this_repository_is_clean():
    finished = subprocess.run([sys.executable, str(ROOT / "scripts" / "scan_secrets.py")], cwd=ROOT,
                              capture_output=True, text=True, timeout=120)
    assert finished.returncode == 0, finished.stdout


# ---- selfcheck ------------------------------------------------------------------------------------------

def test_empty_table_cells_are_found():
    text = "| a | b |\n|---|---|\n| 1 |  |\n| 2 | 3 |\n"
    assert selfcheck.empty_cells(text) == [3]


def write_report(folder, model="gpt-test-mini", break_one=False):
    import report

    reports = folder / "reports"
    reports.mkdir()
    rows = []
    for game in selfcheck.GAMES:
        for run in range(1, 21):
            for step in range(2):
                rows.append({"game": game, "run": run, "step": f"s{step}",
                             "started_at": f"2026-12-04T10:{run:02d}:0{step}.000000Z",
                             "ended_at": f"2026-12-04T10:{run:02d}:0{step}.500000Z", "latency_s": 0.5,
                             "input_tokens": 1000, "output_tokens": 200,
                             "cost_usd": round((1000 * 0.15 + 200 * 0.6) / 1_000_000, 10),
                             "outcome": "ok", "retries": 0, "model": model})
    with (reports / "cost_report_2026-12-04.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=selfcheck.CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    text_rows = [{key: str(value) for key, value in row.items()} for row in rows]
    summary = {"price_input_per_m": 0.15, "price_output_per_m": 0.6, "model": model, "date": "2026-12-04"}
    for game in selfcheck.GAMES:
        summary[game] = report.summarise(game, [row for row in text_rows if row["game"] == game], [])
    if break_one:
        summary["quiz"]["cost_game_avg"] *= 2
    (reports / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (reports / "cost_report_2026-12-04.md").write_text("# report\n", encoding="utf-8")


def test_report_check_recomputes_from_the_csv(tmp_path, monkeypatch):
    monkeypatch.setattr(selfcheck, "ROOT", tmp_path)
    write_report(tmp_path)
    good = selfcheck.Report()
    selfcheck.check_report(good)
    assert not good.failed, good.failed


def test_report_check_catches_an_edited_number_and_the_fake_model(tmp_path, monkeypatch):
    monkeypatch.setattr(selfcheck, "ROOT", tmp_path)
    write_report(tmp_path, model="fake", break_one=True)
    bad = selfcheck.Report()
    selfcheck.check_report(bad)
    messages = " ".join(line[2] for line in bad.failed)
    assert "quiz: these numbers do not match" in messages and "practice model" in messages


def test_selfcheck_runs_and_explains(tmp_path):
    finished = subprocess.run([sys.executable, str(ROOT / "scripts" / "selfcheck.py")], cwd=ROOT,
                              capture_output=True, text=True, timeout=180)
    assert "passed" in finished.stdout and "crashed" not in finished.stdout
    assert finished.returncode in (0, 1)


# ---- runner and attack list ------------------------------------------------------------------------------

def test_player_mode_settings(tmp_path):
    env = arcade_runner.service_env("player", tmp_path, {"LLM_PROVIDER": "openai", "REDIS_URL": "redis://x"})
    assert env["ARCADE_MODE"] == "player" and env["RATE_LIMIT_BACKEND"] == "memory"
    assert env["DATABASE_URL"] == f"sqlite:///{(tmp_path / 'gateway.db').as_posix()}"
    assert env["ARCADE_BIND_HOST"] == "127.0.0.1" and env["FAKE_LEAKY"] == "0"
    assert len(env["JWT_SECRET"]) == 64 and env["JWT_SECRET"] != env["INTERNAL_SECRET"]
    again = arcade_runner.service_env("player", tmp_path, {})
    assert again["JWT_SECRET"] == env["JWT_SECRET"], "secrets must survive a restart"


def test_developer_settings_trust_only_local_proxies(tmp_path):
    env = arcade_runner.service_env("developer", tmp_path, {"JWT_SECRET": "j" * 64, "INTERNAL_SECRET": "i" * 64})
    assert env["JWT_SECRET"] == "j" * 64 and env["NUXT_TRUSTED_PROXIES"] == ""
    assert env["TRUSTED_PROXIES"] == "127.0.0.1,::1" and env["LLM_PROVIDER"] in ("fake", env["LLM_PROVIDER"])
    https = arcade_runner.service_env("developer", tmp_path, {}, https=True)
    assert https["NUXT_TRUSTED_PROXIES"] == "127.0.0.1,::1" and https["SITE_URL"] == "https://arcade.localhost"


def test_every_service_starts_without_uvicorn_proxy_headers():
    for name, command, _ in arcade_runner.commands():
        if name != "web":
            assert "--no-proxy-headers" in command and "127.0.0.1" in command


def test_attack_list_covers_the_brief():
    expected = {"weak_passwords", "duplicate_registration", "login_rate_limit", "jwt_tampering", "refresh_replay",
                "cross_player", "direct_game_ports", "internal_results_forgery", "prompt_injection", "response_scan"}
    assert set(run_attacks.ATTACKS) == expected


def test_start_reports_the_database_without_the_password(monkeypatch):
    import start
    target = start.database_target("postgresql+psycopg://arcade_dev:Sup3rS3cret@localhost:5432/arcade_dev")
    assert target == ("PostgreSQL", "localhost", 5432, "arcade_dev")
    assert "Sup3rS3cret" not in repr(target)
    assert start.database_target("sqlite:///C:/x/gateway.db")[0] == "SQLite"
    assert start.database_target(None)[0] == "SQLite"


def test_start_refuses_when_postgres_is_not_answering(monkeypatch):
    import start
    monkeypatch.setattr(arcade_runner, "port_in_use", lambda port, host=None: False)
    problems = start.check("developer", "built", {
        "DATABASE_URL": "postgresql+psycopg://arcade_dev:pw@127.0.0.1:55999/arcade_dev"})
    assert any("PostgreSQL is not answering on 127.0.0.1:55999" in p for p in problems)


def test_practice_flag_forces_the_fake_model_whatever_env_says(monkeypatch):
    import start
    monkeypatch.setattr(start, "settings_for", lambda mode: {"LLM_PROVIDER": "openai", "LLM_MODEL": "x",
                                                            "DATABASE_URL": "sqlite:///x.db"})
    seen = {}
    monkeypatch.setattr(start, "check", lambda mode, web, overrides: seen.update(overrides) or ["stop here"])
    monkeypatch.setattr(start.runner, "load_pids", lambda: {})
    assert start.main(["--practice"]) == 1
    assert seen["LLM_PROVIDER"] == "fake" and "LLM_MODEL" not in seen and seen["DATABASE_URL"] == "sqlite:///x.db"
