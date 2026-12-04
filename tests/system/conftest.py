import os
os.environ["ARCADE_NO_DOTENV"] = "1"  # never inherit the developer .env (database, Redis, mail, model)
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for folder in ("shared", "harness", "tests", "."):
    path = str(ROOT / folder) if folder != "." else str(ROOT)
    if path not in sys.path:
        sys.path.insert(0, path)

from helpers.services import TEST_SECRET  # noqa: E402,F401  (same name as tests/shared/conftest.py)
