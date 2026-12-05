"""The Player build's settings file: what the first-run pop-up asks for, where it is kept, and the Test Key check.

Kept only in the player's own data folder (player_settings.json, permissions 0600 where the system allows it),
never in the install folder or the repository. as_env() turns it into the same LLM_* and SMTP_* settings the
developer build reads from .env, so the three games build their models exactly the same way.
Standard library only (the launcher runs before anything else is available).
"""
import json
import os
import platform
import urllib.error
import urllib.request
from pathlib import Path

FILE_NAME = "player_settings.json"
WINDOWS = os.name == "nt"

# provider: (label, needs a key, default base URL, example model). Examples checked 2026-12-05: gpt-6-luna in
# OpenAI's model list (API) and pricing page; gemini-3.5-flash-lite on Google's Gemini API models page (GA,
# played on all three games on 2026-12-05, docs/MODEL_AGNOSTIC_PROOF.md); older names such as gpt-4o-mini or gemini-2.5-* are retired.
PROVIDERS = {
    "openai": ("OpenAI", True, "", "gpt-6-luna"),
    "anthropic": ("Anthropic", True, "", "claude-haiku-5-5"),
    "google": ("Google Gemini", True, "", "gemini-3.5-flash-lite"),
    "openrouter": ("OpenRouter", True, "https://openrouter.ai/api/v1", "openai/gpt-6-luna"),
    "ollama": ("Ollama (on this computer)", False, "http://127.0.0.1:11434", "llama3.2"),
    "custom": ("Other OpenAI-compatible server", False, "", "my-model"),
    "fake": ("Practice model (offline, free)", False, "", "fake"),
}
FIELDS = ("provider", "model", "api_key", "base_url", "smtp_host", "smtp_port", "smtp_user", "smtp_password",
          "mail_from")
TEST_TIMEOUT_SECONDS = 20
# A reasoning model may spend a few tokens thinking before it answers; 16 keeps the test tiny but answerable.
OPENAI_TEST_TOKENS = 16
# The provider accepted the key and the model but stopped at the tiny token limit: the connection works.
OUTPUT_LIMIT_PHRASES = ("output limit was reached", "max_tokens was reached")


def default_data_dir():
    if os.environ.get("ARCADE_DATA_DIR"):
        return Path(os.environ["ARCADE_DATA_DIR"])
    if WINDOWS:
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "AIArcade"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "ai-arcade"


def path_in(data_dir):
    return Path(data_dir) / FILE_NAME


def blank():
    return {field: "" for field in FIELDS}


def load(data_dir):
    """The saved settings, or None on first run (no file yet)."""
    path = path_in(data_dir)
    if not path.exists():
        return None
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None
    settings = blank()
    settings.update({key: str(value) for key, value in saved.items() if key in FIELDS and value is not None})
    return settings


def problems(settings):
    """Plain-language reasons the settings cannot be saved yet (empty list = fine)."""
    found = []
    provider = (settings.get("provider") or "").strip().lower()
    if provider not in PROVIDERS:
        found.append("Choose a model provider.")
        return found
    _, needs_key, _, _ = PROVIDERS[provider]
    model = (settings.get("model") or "").strip()
    if not model and provider != "fake":
        found.append("Type the model name (for example " + PROVIDERS[provider][3] + ").")
    if "/" in model and provider not in ("openrouter", "custom", "ollama"):
        found.append("Type the bare model name, without a provider prefix like 'openai/'.")
    if needs_key and not (settings.get("api_key") or "").strip():
        found.append("This provider needs an API key.")
    base = (settings.get("base_url") or "").strip()
    if provider == "custom" and not base:
        found.append("A custom provider needs its base URL (for example http://127.0.0.1:8080/v1).")
    if base and not base.startswith(("http://", "https://")):
        found.append("The base URL must start with http:// or https://.")
    if (settings.get("smtp_host") or "").strip():
        port = (settings.get("smtp_port") or "587").strip()
        if not port.isdigit():
            found.append("The mail port must be a number (587 for most providers).")
        if not (settings.get("smtp_user") or "").strip() or not (settings.get("smtp_password") or "").strip():
            found.append("For password-reset mail, give the email address and its app password.")
    return found


def save(data_dir, settings):
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    clean = blank()
    clean.update({key: str(settings.get(key) or "").strip() for key in FIELDS})
    clean["provider"] = clean["provider"].lower()
    if not clean["base_url"] and clean["provider"] in PROVIDERS:
        clean["base_url"] = PROVIDERS[clean["provider"]][2]
    if clean["provider"] == "fake":
        clean["model"] = "fake"
    path = path_in(data_dir)
    temporary = path.with_name(FILE_NAME + ".tmp")
    # Create the file with owner-only permissions before any secret is written into it.
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(clean, handle, indent=2)
    os.replace(temporary, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return clean


def as_env(settings):
    """The settings the services read (the same names as .env in the developer build)."""
    if not settings:
        return {"LLM_PROVIDER": "fake", "LLM_MODEL": "fake"}
    provider = (settings.get("provider") or "fake").lower()
    env = {
        "LLM_PROVIDER": provider,
        "LLM_MODEL": settings.get("model") or ("fake" if provider == "fake" else ""),
        "LLM_API_KEY": settings.get("api_key") or "",
        "LLM_BASE_URL": settings.get("base_url") or "",
    }
    if (settings.get("smtp_host") or "").strip():
        env.update({
            "SMTP_HOST": settings["smtp_host"].strip(),
            "SMTP_PORT": (settings.get("smtp_port") or "587").strip(),
            "SMTP_USER": settings.get("smtp_user") or "",
            "SMTP_PASSWORD": settings.get("smtp_password") or "",
            "MAIL_FROM": settings.get("mail_from") or settings.get("smtp_user") or "",
        })
    return {key: value for key, value in env.items() if value != "" or key.startswith("LLM_")}


# ---- Test Key --------------------------------------------------------------------------------------------

def _post(url, body, headers):
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="POST",
                                     headers={"content-type": "application/json",
                                              "user-agent": f"ai-arcade-player/{platform.system().lower()}",
                                              **headers})
    with urllib.request.urlopen(request, timeout=TEST_TIMEOUT_SECONDS) as reply:
        return json.loads(reply.read().decode("utf-8"))


def _error_text(error):
    if isinstance(error, urllib.error.HTTPError):
        try:
            body = json.loads(error.read().decode("utf-8", errors="replace"))
            detail = body.get("error", body)
            if isinstance(detail, dict):
                detail = detail.get("message") or detail.get("type") or json.dumps(detail)[:200]
        except ValueError:
            detail = error.reason
        hint = {401: " Check the API key.", 403: " The key is not allowed to use this model.",
                404: " Check the model name and base URL.", 429: " The provider says: slow down or add credit."}
        return f"HTTP {error.code}: {str(detail)[:200]}.{hint.get(error.code, '')}"
    if isinstance(error, urllib.error.URLError):
        return f"Cannot reach the server ({error.reason}). Check the base URL and your internet connection."
    return f"{type(error).__name__}: {str(error)[:200]}"


def test_request(settings):
    """(url, body, headers) for a 1-token completion with these settings. Split out so tests need no network."""
    provider = (settings.get("provider") or "").lower()
    model = settings.get("model") or ""
    key = settings.get("api_key") or ""
    base = (settings.get("base_url") or PROVIDERS.get(provider, ("", False, "", ""))[2]).rstrip("/")
    if provider == "anthropic":
        return (f"{base or 'https://api.anthropic.com'}/v1/messages",
                {"model": model, "max_tokens": 1, "messages": [{"role": "user", "content": "Say OK"}]},
                {"x-api-key": key, "anthropic-version": "2023-06-01"})
    if provider == "google" and not settings.get("base_url"):
        return (f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                {"contents": [{"parts": [{"text": "Say OK"}]}], "generationConfig": {"maxOutputTokens": 1}},
                {"x-goog-api-key": key})
    if provider == "ollama":
        base = base or "http://127.0.0.1:11434"
        base = base if base.endswith("/v1") else base + "/v1"
    elif provider == "openai":
        base = base or "https://api.openai.com/v1"
    headers = {"authorization": f"Bearer {key}"} if key else {}
    body = {"model": model, "messages": [{"role": "user", "content": "Say OK"}]}
    if provider == "openai":
        # Newer OpenAI models (reasoning ones included) reject max_tokens and want max_completion_tokens.
        body["max_completion_tokens"] = OPENAI_TEST_TOKENS
    else:
        body["max_tokens"] = 1
    return f"{base}/chat/completions", body, headers


def _with_completion_tokens(body):
    """The same request with max_completion_tokens instead of max_tokens (for servers that ask for it)."""
    changed = {k: v for k, v in body.items() if k != "max_tokens"}
    changed["max_completion_tokens"] = OPENAI_TEST_TOKENS
    return changed


def test_key(settings, post=_post):
    """Make one tiny request. Returns (ok, message). The key is sent only to the provider chosen."""
    found = problems(settings)
    if found:
        return False, found[0]
    if (settings.get("provider") or "").lower() == "fake":
        return True, "The practice model needs no key. Connection verified!"
    url, body, headers = test_request(settings)
    try:
        post(url, body, headers)
    except Exception as error:  # every failure becomes a message for the pop-up
        message = _error_text(error)
        if any(phrase in message for phrase in OUTPUT_LIMIT_PHRASES):
            return True, "Connection verified!"
        # An OpenAI-compatible server that wants max_completion_tokens: ask once more the way it asks.
        if "max_tokens" in body and "max_completion_tokens" in message:
            try:
                post(url, _with_completion_tokens(body), headers)
            except Exception as again:
                return False, _error_text(again)
            return True, "Connection verified!"
        return False, message
    return True, "Connection verified!"
