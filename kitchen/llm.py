import os
import threading
from contextvars import ContextVar

os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

from crewai import LLM, BaseLLM
from crewai_core.printer import _suppress_console_output, set_suppress_console_output

from arcade import is_fake, llm_settings, setting
from fake_model import fake_reply, fake_usage

GAME = "kitchen"
ROLE_STEPS = {"Pantry Inspector": "inspector", "Chef": "chef", "Nutritionist": "nutritionist",
              "Food Critic": "critic"}
PROVIDERS = {"google": "gemini", "google_genai": "gemini", "custom": "openai"}

fake_usage_total = ContextVar("kitchen_fake_usage", default=None)
_lock = threading.Lock()


def message_text(messages):
    if isinstance(messages, str):
        return messages
    parts = []
    for message in messages or []:
        content = message.get("content", "") if isinstance(message, dict) else getattr(message, "content", "")
        if isinstance(content, list):
            content = " ".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in content)
        parts.append(str(content))
    return "\n\n".join(parts)


class FakeCrewLLM(BaseLLM):
    def call(self, messages, tools=None, callbacks=None, available_functions=None, from_task=None,
             from_agent=None, response_model=None):
        prompt = message_text(messages)
        step = ROLE_STEPS.get(getattr(from_agent, "role", ""), "default")
        reply = fake_reply(GAME, step, prompt)
        usage = fake_usage(prompt, reply)
        total = fake_usage_total.get()
        if total is not None:
            with _lock:
                total["input_tokens"] += usage["input_tokens"]
                total["output_tokens"] += usage["output_tokens"]
        return reply

    def supports_function_calling(self):
        return False

    def supports_stop_words(self):
        return False

    def get_context_window_size(self):
        return 32000


def provider_prefix():
    provider = llm_settings()["LLM_PROVIDER"].lower()
    return PROVIDERS.get(provider, provider)


def model_name():
    return llm_settings()["LLM_MODEL"]


def get_llm():
    settings = llm_settings()
    if is_fake():
        return FakeCrewLLM(model="fake")
    options = {"model": f"{provider_prefix()}/{settings['LLM_MODEL']}",
               "timeout": float(setting("LLM_TIMEOUT_SECONDS", "30")),
               "max_retries": int(setting("LLM_MAX_RETRIES", "2"))}
    # No temperature: the provider's default works with every model, while reasoning models reject any other
    # value with a 400 (Decision 123). Pass score, allergies and redos are decided by code, not by randomness.
    if settings["LLM_API_KEY"]:
        options["api_key"] = settings["LLM_API_KEY"]
    if settings["LLM_BASE_URL"]:
        options["base_url"] = settings["LLM_BASE_URL"]
    return LLM(**options)


def reset_suppress_console_output(token):
    _suppress_console_output.reset(token)
