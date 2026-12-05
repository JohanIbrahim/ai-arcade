import time
from functools import lru_cache

import guard
import recorder
import tracing
from arcade import is_fake, llm_settings, setting
from fake_model import fake_reply, fake_usage

GAME = "mystery"
PROVIDERS = {"google": "google_genai", "gemini": "google_genai", "google_genai": "google_genai",
             "openai": "openai", "anthropic": "anthropic", "ollama": "ollama",
             "openrouter": "openai", "custom": "openai"}


class ModelFailed(RuntimeError):
    pass


def model_name():
    return llm_settings()["LLM_MODEL"]


def provider_name(provider):
    provider = provider.lower()
    return PROVIDERS.get(provider, provider)


@lru_cache(maxsize=4)
def chat_model(provider, model, api_key, base_url, timeout, retries):
    from langchain.chat_models import init_chat_model

    options = {"timeout": timeout, "max_retries": retries}
    if api_key:
        options["api_key"] = api_key
    if base_url:
        options["base_url"] = base_url
    if provider == "openai":
        options["stream_usage"] = True
    return init_chat_model(model=model, model_provider=provider, **options)


def real_model():
    settings = llm_settings()
    return chat_model(provider_name(settings["LLM_PROVIDER"]), settings["LLM_MODEL"], settings["LLM_API_KEY"],
                      settings["LLM_BASE_URL"], timeout_seconds(),
                      int(setting("LLM_MAX_RETRIES", "2")))


def timeout_seconds():
    return min(float(setting("LLM_TIMEOUT_SECONDS", "30")), guard.MODEL_TIMEOUT_SECONDS)


def fake_prompt(system, user):
    return f"{system}\n\n{user}"


UNKNOWN_USAGE = {"input_tokens": None, "output_tokens": None}


def usage_of(message):
    """The provider's own token counts. LangChain's usage_metadata already normalises them: input_tokens
    include cached input, output_tokens include reasoning (OpenAI) or thinking (Gemini). No usage returned
    means unknown (None), never an estimate."""
    usage = getattr(message, "usage_metadata", None) or {}
    if usage.get("input_tokens") is None or usage.get("output_tokens") is None:
        return dict(UNKNOWN_USAGE)
    return {"input_tokens": int(usage["input_tokens"]), "output_tokens": int(usage["output_tokens"]),
            "cached_input_tokens": (usage.get("input_token_details") or {}).get("cache_read"),
            "reasoning_tokens": (usage.get("output_token_details") or {}).get("reasoning")}


def text_of(message):
    content = getattr(message, "content", message)
    if isinstance(content, list):
        return "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in content)
    return str(content)


def ask(step, system, user):
    chunks = list(stream(step, system, user))
    text = "".join(piece for piece in chunks if isinstance(piece, str))
    usage = next(piece for piece in chunks if isinstance(piece, dict))
    return text, usage


def stream(step, system, user):
    started = time.time()
    prompt = fake_prompt(system, user)
    model = model_name()
    try:
        if is_fake():
            reply = fake_reply(GAME, step, prompt)
            for index, word in enumerate(reply.split(" ")):
                yield word if index == 0 else " " + word
            usage = fake_usage(prompt, reply)
        else:
            from langchain_core.messages import HumanMessage, SystemMessage

            full = None
            for chunk in real_model().stream([SystemMessage(system), HumanMessage(user)]):
                if time.time() - started > guard.MODEL_TIMEOUT_SECONDS:
                    raise guard.ModelTimeout("stream took too long")
                full = chunk if full is None else full + chunk
                piece = text_of(chunk)
                if piece:
                    yield piece
            reply = text_of(full) if full is not None else ""
            usage = usage_of(full)
    except Exception as error:
        outcome = "timeout" if isinstance(error, TimeoutError) else "error"
        recorder.record(GAME, step, started, None, None, model, outcome=outcome)
        tracing.model_span(GAME, step, prompt, "", started, outcome=outcome)
        raise ModelFailed(type(error).__name__) from error
    recorder.record(GAME, step, started, usage["input_tokens"], usage["output_tokens"], model, details=usage)
    tracing.model_span(GAME, step, prompt, reply, started, usage["input_tokens"], usage["output_tokens"])
    yield usage
