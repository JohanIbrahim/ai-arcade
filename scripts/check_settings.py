import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))

from arcade import setting


def main(names):
    if not names:
        print("Usage: python scripts/check_settings.py NAME [NAME ...]")
        return 2
    for name in names:
        try:
            setting(name)
        except RuntimeError as error:
            print(f"Missing setting: {error}")
            return 1
    print("All settings present: " + ", ".join(names))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
