import os
from typing import AsyncGenerator

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from arcade import is_fake, llm_settings, setting
from fake_model import fake_reply, fake_usage

GAME = "quiz"
LITELLM_PREFIX = {"google": "gemini", "google_genai": "gemini", "custom": "openai"}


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
               "drop_params": True}
    if settings["LLM_API_KEY"]:
        options["api_key"] = settings["LLM_API_KEY"]
    if settings["LLM_BASE_URL"]:
        options["api_base"] = settings["LLM_BASE_URL"]
    return LiteLlm(**options)
