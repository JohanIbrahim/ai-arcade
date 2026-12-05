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


@pytest.mark.parametrize("provider,model,base_url", [
    ("openai", "gpt-6-luna", ""),
    ("anthropic", "claude-haiku-5-5", ""),
    ("google", "gemini-3.5-flash-lite", ""),
    ("openrouter", "openai/gpt-6-luna", "https://openrouter.ai/api/v1"),
    ("ollama", "llama3.2", "http://127.0.0.1:11434"),
    ("custom", "my-model", "http://127.0.0.1:9/v1"),
])
def test_every_settings_provider_builds_a_client(monkeypatch, provider, model, base_url):
    # CrewAI loads Anthropic and Gemini through optional packages; without them a real game failed at once with
    # ImportError. Every provider in the Player's settings window must at least build (no network call here).
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("LLM_MODEL", model)
    monkeypatch.setenv("LLM_API_KEY", "not-a-real-key")
    monkeypatch.setenv("LLM_BASE_URL", base_url)
    assert model in str(getattr(llm.get_llm(), "model", ""))


def test_crew_usage_unknown_when_provider_reports_none(monkeypatch):
    import crew

    monkeypatch.setenv("LLM_PROVIDER", "openai")
    total = {}
    crew.add_usage(total, {"input_tokens": 10, "output_tokens": 5})
    assert crew.usage_of({}, total) == {"input_tokens": 10, "output_tokens": 5}
    crew.add_usage(total, None)
    assert crew.usage_of({}, total) == {"input_tokens": None, "output_tokens": None}
    assert crew.usage_of({}, {}) == {"input_tokens": None, "output_tokens": None}


def test_crew_usage_reads_provider_metrics():
    import types

    import crew

    metrics = types.SimpleNamespace(successful_requests=2, prompt_tokens=900, completion_tokens=300,
                                    cached_prompt_tokens=100, reasoning_tokens=50)
    assert crew.crew_usage(types.SimpleNamespace(usage_metrics=metrics)) == {
        "input_tokens": 900, "output_tokens": 300, "cached_input_tokens": 100, "reasoning_tokens": 50}
    assert crew.crew_usage(types.SimpleNamespace(usage_metrics=None)) is None
