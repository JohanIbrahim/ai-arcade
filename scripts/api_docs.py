"""Read-only FastAPI docs for one service, without turning docs on in the running arcade.

Run it with that service's own virtualenv, from the repository folder (Windows shown):
  gateway\\.venv\\Scripts\\python.exe scripts\\api_docs.py gateway   -> http://127.0.0.1:8390/docs
  mystery\\.venv\\Scripts\\python.exe scripts\\api_docs.py mystery   -> http://127.0.0.1:8391/docs
  kitchen\\.venv\\Scripts\\python.exe scripts\\api_docs.py kitchen   -> http://127.0.0.1:8392/docs
  quiz\\.venv\\Scripts\\python.exe scripts\\api_docs.py quiz         -> http://127.0.0.1:8393/docs
Ctrl+C stops it.

The real services keep docs_url, redoc_url and openapi_url switched off (an open /docs is something the brief's
checker attacks). This script imports the same app object, asks FastAPI for its OpenAPI schema and serves only the
docs pages on a separate port, bound to 127.0.0.1. It is isolated: it never reads .env, uses the practice model,
throw-away secrets and a temporary data folder, and starts none of the service's background work. "Try it out" is
switched off: real calls need the sign-in cookie (gateway) or the internal secret (games), so play through
http://localhost:3100 instead.
"""
import argparse
import os
import secrets
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS_PORTS = {"gateway": 8390, "mystery": 8391, "kitchen": 8392, "quiz": 8393}
LIVE_PORTS = {"gateway": 8300, "mystery": 8301, "kitchen": 8302, "quiz": 8303}


def isolate(data_dir):
    """Settings for importing the app only: nothing from .env, no real model, no real database or secrets."""
    os.environ.update({
        "ARCADE_NO_DOTENV": "1",
        "ARCADE_MODE": "developer",
        "ARCADE_DATA_DIR": str(data_dir),
        "LLM_PROVIDER": "fake",
        "LLM_MODEL": "fake",
        "DATABASE_URL": f"sqlite:///{(Path(data_dir) / 'docs.db').as_posix()}",
        "RATE_LIMIT_BACKEND": "memory",
        "JWT_SECRET": secrets.token_hex(32),
        "INTERNAL_SECRET": secrets.token_hex(32),
    })
    for name in ("REDIS_URL", "GAMES_DATABASE_URL", "LOG_DIR", "CALL_LOG_PATH", "TRACE_ENDPOINT", "GATEWAY_URL"):
        os.environ.pop(name, None)


def docs_app(service, schema):
    from fastapi import FastAPI
    from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html

    schema = dict(schema)
    schema["servers"] = [{"url": f"http://127.0.0.1:{LIVE_PORTS[service]}",
                          "description": "the running service (calls need the cookie or the internal secret)"}]
    title = f"AI Arcade {service} API (read-only docs)"
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/openapi.json", include_in_schema=False)
    def openapi():
        return schema

    @app.get("/docs", include_in_schema=False)
    def swagger():
        return get_swagger_ui_html(openapi_url="/openapi.json", title=title,
                                   swagger_ui_parameters={"supportedSubmitMethods": []})

    @app.get("/redoc", include_in_schema=False)
    def redoc():
        return get_redoc_html(openapi_url="/openapi.json", title=title)

    return app


def load_schema(service):
    folder = ROOT / service
    sys.path[:0] = [str(folder), str(ROOT / "shared"), str(ROOT / "harness")]
    os.chdir(folder)
    import main  # the service's own main.py (each service runs this script with its own venv)
    import warnings

    with warnings.catch_warnings():
        # The gateway's one forwarding function serves several methods; FastAPI warns that they share an id.
        warnings.filterwarnings("ignore", message="Duplicate Operation ID")
        return main.app.openapi()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Serve read-only FastAPI docs for one AI Arcade service.")
    parser.add_argument("service", choices=sorted(DOCS_PORTS))
    parser.add_argument("--port", type=int, default=None, help="default 8390 (gateway) to 8393 (quiz)")
    parser.add_argument("--print", action="store_true", help="print the endpoint list and exit, serve nothing")
    args = parser.parse_args(argv)

    expected = ROOT / args.service / ".venv"
    if Path(sys.prefix).resolve() != expected.resolve():
        print(f"Run this with {args.service}'s own Python: {Path(args.service) / '.venv' / 'Scripts' / 'python.exe'}"
              f" scripts/api_docs.py {args.service}")
        return 2
    isolate(tempfile.mkdtemp(prefix=f"arcade_docs_{args.service}_"))
    schema = load_schema(args.service)
    if args.print:
        for path, methods in sorted(schema.get("paths", {}).items()):
            print(f"{' '.join(method.upper() for method in methods):<12} {path}")
        return 0

    import uvicorn

    port = args.port or DOCS_PORTS[args.service]
    print(f"Read-only docs for {args.service}: http://127.0.0.1:{port}/docs  (ReDoc: /redoc)   Ctrl+C stops it.")
    uvicorn.run(docs_app(args.service, schema), host="127.0.0.1", port=port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
