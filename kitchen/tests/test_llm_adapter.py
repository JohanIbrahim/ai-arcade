import pytest

import llm


@pytest.mark.parametrize("provider,model,expected", [
    ("openai", "gpt-4o-mini", "openai/gpt-4o-mini"),
    ("anthropic", "claude-haiku-4-5", "anthropic/claude-haiku-4-5"),
    ("google", "gemini-2.5-flash", "gemini/gemini-2.5-flash"),
    ("ollama", "llama3.2", "ollama/llama3.2"),
    ("openrouter", "meta-llama/llama-3.1-8b-instruct", "openrouter/meta-llama/llama-3.1-8b-instruct"),
])
def test_real_llm_model_string(monkeypatch, provider, model, expected):
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("LLM_MODEL", model)
    monkeypatch.setenv("LLM_API_KEY", "not-a-real-key")
    assert f"{llm.provider_prefix()}/{llm.model_name()}" == expected


def test_fake_llm_when_provider_fake(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    assert isinstance(llm.get_llm(), llm.FakeCrewLLM)


def test_real_llm_builds_without_network(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("LLM_API_KEY", "not-a-real-key")
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9/v1")
    built = llm.get_llm()
    assert "gpt-4o-mini" in str(getattr(built, "model", ""))
