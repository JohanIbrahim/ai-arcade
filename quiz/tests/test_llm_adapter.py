import pytest

import llm


def test_fake_model_when_provider_fake(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    assert isinstance(llm.get_model("rookie"), llm.FakeAdkLlm)


@pytest.mark.parametrize("provider,model,expected", [
    ("openai", "gpt-4o-mini", "openai/gpt-4o-mini"),
    ("anthropic", "claude-haiku-4-5", "anthropic/claude-haiku-4-5"),
    ("ollama", "llama3.2", "ollama/llama3.2"),
    ("openrouter", "meta-llama/llama-3.1-8b-instruct", "openrouter/meta-llama/llama-3.1-8b-instruct"),
])
def test_litellm_model_string(monkeypatch, provider, model, expected):
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("LLM_MODEL", model)
    monkeypatch.setenv("LLM_API_KEY", "not-a-real-key")
    assert llm.get_model("host").model == expected


def test_google_without_base_url_uses_native_gemini(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "google")
    monkeypatch.setenv("LLM_MODEL", "gemini-2.5-flash")
    monkeypatch.setenv("LLM_API_KEY", "not-a-real-key")
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    assert llm.get_model("host") == "gemini-2.5-flash"
