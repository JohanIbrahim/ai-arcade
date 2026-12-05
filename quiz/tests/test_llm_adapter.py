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


def test_litellm_asks_for_no_hidden_reasoning(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_MODEL", "gpt-6-luna")
    monkeypatch.setenv("LLM_API_KEY", "not-a-real-key")
    model = llm.get_model("host")
    assert model._additional_args["reasoning_effort"] == "none"
    assert model._additional_args["drop_params"] is True


def test_google_without_base_url_uses_native_gemini(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "google")
    monkeypatch.setenv("LLM_MODEL", "gemini-2.5-flash")
    monkeypatch.setenv("LLM_API_KEY", "not-a-real-key")
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    assert llm.get_model("host") == "gemini-2.5-flash"


def usage(**counts):
    from google.genai import types

    return types.GenerateContentResponseUsageMetadata(**counts)


def test_usage_missing_is_unknown_not_zero():
    assert llm.usage_tokens(None)[:2] == (None, None)
    assert llm.usage_tokens(usage(prompt_token_count=12))[:2] == (None, None)


def test_litellm_usage_already_includes_reasoning(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    tokens_in, tokens_out, details = llm.usage_tokens(usage(prompt_token_count=100, candidates_token_count=60,
                                                            thoughts_token_count=40, cached_content_token_count=20))
    assert (tokens_in, tokens_out) == (100, 60)
    assert details == {"cached_input_tokens": 20, "reasoning_tokens": 40}


def test_native_gemini_adds_thinking_to_output(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "google")
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    tokens_in, tokens_out, _ = llm.usage_tokens(usage(prompt_token_count=100, candidates_token_count=60,
                                                      thoughts_token_count=40))
    assert (tokens_in, tokens_out) == (100, 100)
