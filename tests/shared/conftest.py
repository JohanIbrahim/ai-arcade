import os
os.environ["ARCADE_NO_DOTENV"] = "1"  # never inherit the developer .env (database, Redis, mail, model)
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for folder in ("shared", "harness"):
    path = str(ROOT / folder)
    if path not in sys.path:
        sys.path.insert(0, path)

import fake_model
import recorder

TEST_SECRET = "test-internal-secret-0123456789abcdef"


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    for name in ("LLM_PROVIDER", "LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL", "FAKE_LEAKY", "CALL_LOG_PATH",
                 "GATEWAY_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("INTERNAL_SECRET", TEST_SECRET)
    recorder.clear_calls()
    fake_model.clear_failures()
    fake_model.clear_prompts()
    yield
    recorder.clear_calls()
    fake_model.clear_failures()
    fake_model.clear_prompts()
