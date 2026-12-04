import subprocess
import sys
from pathlib import Path

import pytest

import arcade

ROOT = Path(__file__).resolve().parents[2]


def test_missing_setting_stops_with_its_name(monkeypatch):
    monkeypatch.delenv("DOES_NOT_EXIST", raising=False)
    with pytest.raises(RuntimeError, match="DOES_NOT_EXIST"):
        arcade.setting("DOES_NOT_EXIST")


def test_blank_setting_counts_as_missing(monkeypatch):
    monkeypatch.setenv("BLANK_ONE", "   ")
    with pytest.raises(RuntimeError, match="BLANK_ONE"):
        arcade.setting("BLANK_ONE")


def test_default_used_when_missing(monkeypatch):
    monkeypatch.delenv("NOT_SET_HERE", raising=False)
    assert arcade.setting("NOT_SET_HERE", "fallback") == "fallback"
    assert arcade.setting("NOT_SET_HERE", "") == ""


def test_setting_is_trimmed(monkeypatch):
    monkeypatch.setenv("SPACED", "  value  ")
    assert arcade.setting("SPACED") == "value"


def test_llm_defaults_are_fake():
    settings = arcade.llm_settings()
    assert settings == {"LLM_PROVIDER": "fake", "LLM_MODEL": "fake", "LLM_API_KEY": "", "LLM_BASE_URL": ""}
    assert arcade.is_fake()


def test_real_provider_is_not_fake(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    assert not arcade.is_fake()
    monkeypatch.setenv("LLM_PROVIDER", "FAKE")
    assert arcade.is_fake()


def test_check_settings_script_names_missing_setting():
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_settings.py"), "DOES_NOT_EXIST"],
                          capture_output=True, text=True)
    assert done.returncode != 0
    assert "DOES_NOT_EXIST" in done.stdout


def test_ask_fake_script_answers():
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "ask_fake.py"), "mystery", "suspect"],
                          capture_output=True, text=True)
    assert done.returncode == 0
    assert done.stdout.strip()


def test_report_result_without_gateway_returns_false():
    assert arcade.report_result("quiz", "TQ-ABCDEFGH", "g1", "win", 3, 5) is False


def test_report_result_never_raises_when_gateway_down(monkeypatch):
    monkeypatch.setenv("GATEWAY_URL", "http://127.0.0.1:9")
    monkeypatch.setattr(arcade.time, "sleep", lambda seconds: None)
    assert arcade.report_result("quiz", "TQ-ABCDEFGH", "g1", "win", 3, 5) is False


def test_report_result_posts_with_secret(monkeypatch):
    sent = {}

    class Reply:
        status_code = 200

    def fake_post(url, json, headers, timeout):
        sent.update(url=url, json=json, headers=headers, timeout=timeout)
        return Reply()

    import httpx
    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setenv("GATEWAY_URL", "http://gateway:8300/")
    assert arcade.report_result("quiz", "TQ-ABCDEFGH", "g1", "win", 3, 5) is True
    assert sent["url"] == "http://gateway:8300/internal/results"
    assert sent["headers"]["x-internal-secret"] == arcade.setting("INTERNAL_SECRET")
    assert sent["json"]["game_ref"] == "g1"
    assert sent["timeout"] == 5
