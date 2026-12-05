import pytest

import llm


@pytest.mark.parametrize("provider,expected", [("openai", "openai"), ("anthropic", "anthropic"),
                                               ("google", "google_genai"), ("gemini", "google_genai"),
                                               ("ollama", "ollama"), ("openrouter", "openai")])
def test_provider_mapping(provider, expected):
    assert llm.provider_name(provider) == expected


@pytest.mark.parametrize("provider,model", [("openai", "gpt-4o-mini"), ("anthropic", "claude-haiku-4-5"),
                                            ("ollama", "llama3.2")])
def test_real_model_builds_without_network(monkeypatch, provider, model):
    llm.chat_model.cache_clear()
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("LLM_MODEL", model)
    monkeypatch.setenv("LLM_API_KEY", "not-a-real-key")
    chat = llm.real_model()
    assert model in repr(chat) or getattr(chat, "model", None) == model or getattr(chat, "model_name", None) == model
    llm.chat_model.cache_clear()


def test_openai_compatible_base_url(monkeypatch):
    llm.chat_model.cache_clear()
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    monkeypatch.setenv("LLM_MODEL", "meta-llama/llama-3.1-8b-instruct")
    monkeypatch.setenv("LLM_API_KEY", "not-a-real-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
    chat = llm.real_model()
    assert "openrouter.ai" in str(getattr(chat, "openai_api_base", "") or getattr(chat, "base_url", ""))
    llm.chat_model.cache_clear()


def test_usage_missing_is_unknown_not_an_estimate():
    import types

    assert llm.usage_of(None) == {"input_tokens": None, "output_tokens": None}
    assert llm.usage_of(types.SimpleNamespace(usage_metadata={"input_tokens": 5})) == {
        "input_tokens": None, "output_tokens": None}


def test_usage_keeps_cached_and_reasoning_breakdown():
    import types

    message = types.SimpleNamespace(usage_metadata={
        "input_tokens": 300, "output_tokens": 120, "input_token_details": {"cache_read": 128},
        "output_token_details": {"reasoning": 64}})
    assert llm.usage_of(message) == {"input_tokens": 300, "output_tokens": 120, "cached_input_tokens": 128,
                                     "reasoning_tokens": 64}
