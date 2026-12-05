import os
from typing import AsyncGenerator

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from arcade import is_fake, llm_settings, setting
from fake_model import fake_reply, fake_usage

GAME = "quiz"
LITELLM_PREFIX = {"google": "gemini", "google_genai": "gemini", "custom": "openai"}
# The one cost and latency change (Decision 124): the quiz agents write a short JSON object each, so they ask
# reasoning models for no hidden reasoning. LiteLLM maps reasoning_effort for each provider; with drop_params
# it is dropped for models that do not support it. Measured before and after in reports/runs/.
REASONING_EFFORT = "none"


def request_text(llm_request):
    parts = []
    config = getattr(llm_request, "config", None)
    system = getattr(config, "system_instruction", None) if config else None
    if system:
        parts.append(system if isinstance(system, str) else str(system))
    for content in getattr(llm_request, "contents", None) or []:
        for part in content.parts or []:
            if getattr(part, "text", None):
                parts.append(part.text)
    return "\n\n".join(parts)


class FakeAdkLlm(BaseLlm):
    step: str = "default"

    async def generate_content_async(self, llm_request, stream=False) -> AsyncGenerator[LlmResponse, None]:
        prompt = request_text(llm_request)
        reply = fake_reply(GAME, self.step, prompt)
        usage = fake_usage(prompt, reply)
        yield LlmResponse(
            content=types.Content(role="model", parts=[types.Part(text=reply)]),
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=usage["input_tokens"], candidates_token_count=usage["output_tokens"],
                total_token_count=usage["input_tokens"] + usage["output_tokens"]))


def model_name():
    return llm_settings()["LLM_MODEL"]


def native_gemini():
    """True when ADK calls Gemini itself (no LiteLLM): its usage counts thinking apart from the answer."""
    settings = llm_settings()
    return (not is_fake() and settings["LLM_PROVIDER"].lower() in ("google", "gemini", "google_genai")
            and not settings["LLM_BASE_URL"])


def usage_tokens(usage):
    """(input, output, details) from ADK usage_metadata; (None, None, {}) when the provider sent none.

    Normalised so output always includes thinking/reasoning: Gemini's own API reports thoughts_token_count
    apart from candidates_token_count (both are billed as output), while LiteLLM's completion_tokens already
    include reasoning and thoughts_token_count is only a breakdown. Cached input is part of the input count.
    """
    if usage is None:
        return None, None, {}
    tokens_in = getattr(usage, "prompt_token_count", None)
    tokens_out = getattr(usage, "candidates_token_count", None)
    thoughts = getattr(usage, "thoughts_token_count", None)
    details = {"cached_input_tokens": getattr(usage, "cached_content_token_count", None),
               "reasoning_tokens": thoughts}
    if tokens_in is None or tokens_out is None:
        return None, None, details
    tokens_out = int(tokens_out) + (int(thoughts or 0) if native_gemini() else 0)
    return int(tokens_in), tokens_out, details


def get_model(step="default"):
    settings = llm_settings()
    if is_fake():
        return FakeAdkLlm(model="fake", step=step)
    provider = settings["LLM_PROVIDER"].lower()
    if provider in ("google", "gemini", "google_genai") and not settings["LLM_BASE_URL"]:
        if settings["LLM_API_KEY"]:
            os.environ["GOOGLE_API_KEY"] = settings["LLM_API_KEY"]
        return settings["LLM_MODEL"]
    from google.adk.models.lite_llm import LiteLlm

    options = {"model": f"{LITELLM_PREFIX.get(provider, provider)}/{settings['LLM_MODEL']}",
               "timeout": float(setting("LLM_TIMEOUT_SECONDS", "30")),
               "num_retries": int(setting("LLM_MAX_RETRIES", "2")),
               # Reasoning models (for example OpenAI's newest) accept only their default temperature: LiteLLM
               # then drops the agent's tuned temperature instead of failing the call (Decision 123).
               "drop_params": True,
               "reasoning_effort": REASONING_EFFORT}
    if settings["LLM_API_KEY"]:
        options["api_key"] = settings["LLM_API_KEY"]
    if settings["LLM_BASE_URL"]:
        options["api_base"] = settings["LLM_BASE_URL"]
    return LiteLlm(**options)
