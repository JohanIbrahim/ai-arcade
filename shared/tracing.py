"""Optional OpenTelemetry traces for developers (for example Arize Phoenix on 127.0.0.1:6006).

Off unless TRACE_ENDPOINT is set and the OpenTelemetry packages are installed
(pip install -r requirements-tracing.txt). With it off every function here does nothing,
so tests and the Player build need no trace collector. Full prompts and replies go
here only, never into the application logs.
"""
import contextlib
import logging
import threading
import time

import recorder
from arcade import llm_settings, setting

log = logging.getLogger("arcade.tracing")
MAX_ATTRIBUTE_LENGTH = 8000

_state = {"key": None, "tracer": None, "provider": None}
_lock = threading.Lock()
TEST_EXPORTER = None


def enabled():
    return tracer() is not None


def _build(endpoint, service):
    try:
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
    except ImportError:
        log.warning("TRACE_ENDPOINT is set but opentelemetry-sdk is not installed; tracing is off.")
        return None, None
    provider = TracerProvider(resource=Resource.create({"service.name": service}))
    if TEST_EXPORTER is not None:
        provider.add_span_processor(SimpleSpanProcessor(TEST_EXPORTER))
    else:
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        except ImportError:
            log.warning("opentelemetry-exporter-otlp-proto-http is not installed; tracing is off.")
            return None, None
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    return provider, provider.get_tracer("ai-arcade")


def tracer():
    endpoint = setting("TRACE_ENDPOINT", "")
    if not endpoint:
        return None
    service = setting("SERVICE_NAME", "") or "arcade"
    key = (endpoint, service, id(TEST_EXPORTER))
    with _lock:
        if _state["key"] != key:
            if _state["provider"] is not None:
                with contextlib.suppress(Exception):
                    _state["provider"].shutdown()
            provider, built = _build(endpoint, service)
            _state.update(key=key, tracer=built, provider=provider)
        return _state["tracer"]


def shutdown():
    with _lock:
        if _state["provider"] is not None:
            with contextlib.suppress(Exception):
                _state["provider"].shutdown()
        _state.update(key=None, tracer=None, provider=None)


def _cut(value):
    text = value if isinstance(value, str) else str(value)
    return text[:MAX_ATTRIBUTE_LENGTH]


def base_attributes(game=None, step=None):
    settings = llm_settings()
    attributes = {"request_id": recorder.current_request_id.get() or "", "llm.provider": settings["LLM_PROVIDER"],
                  "llm.model": settings["LLM_MODEL"], "llm.model_name": settings["LLM_MODEL"]}
    if game:
        attributes["game"] = game
    if step:
        attributes["step"] = step
    player = recorder.current_player.get()
    if player:
        attributes["player_id"] = player
    return attributes


@contextlib.contextmanager
def span(name, game=None, step=None, **attributes):
    """A span around a block (a game action, a crew run, a quiz round). No-op when tracing is off."""
    active = tracer()
    if active is None:
        yield None
        return
    values = base_attributes(game, step)
    values.update({key: _cut(value) if isinstance(value, str) else value for key, value in attributes.items()
                   if value is not None})
    with active.start_as_current_span(name, attributes=values) as current:
        yield current


def model_span(game, step, prompt, reply, started, input_tokens=0, output_tokens=0, outcome="ok"):
    """Record one finished model call with its full prompt and reply (developer tracing only)."""
    active = tracer()
    if active is None:
        return None
    values = base_attributes(game, step)
    values.update({
        "openinference.span.kind": "LLM",
        "input.value": _cut(prompt or ""), "output.value": _cut(reply or ""),
        "llm.input_messages.0.message.role": "user", "llm.input_messages.0.message.content": _cut(prompt or ""),
        "llm.output_messages.0.message.role": "assistant",
        "llm.output_messages.0.message.content": _cut(reply or ""),
        "llm.token_count.prompt": int(input_tokens or 0), "llm.token_count.completion": int(output_tokens or 0),
        "llm.token_count.total": int(input_tokens or 0) + int(output_tokens or 0), "outcome": outcome,
    })
    current = active.start_span(f"{game}.{step}", attributes=values, start_time=int(started * 1e9))
    current.end(end_time=int(time.time() * 1e9))
    return current
