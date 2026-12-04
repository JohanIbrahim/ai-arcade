import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))

from fake_model import FAKE_ANSWERS, fake_reply


def main(argv):
    if not argv or argv[0] not in FAKE_ANSWERS:
        print("Usage: python scripts/ask_fake.py <" + "|".join(FAKE_ANSWERS) + "> [step]")
        return 2
    game = argv[0]
    step = argv[1] if len(argv) > 1 else "default"
    if step not in FAKE_ANSWERS[game]:
        print(f"Unknown step {step!r} for {game}. Steps: {', '.join(FAKE_ANSWERS[game])}")
        return 2
    print(fake_reply(game, step, "Where were you last night?"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
