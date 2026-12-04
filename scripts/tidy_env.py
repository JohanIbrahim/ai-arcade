"""Tidy the developer's .env without ever printing a value: python scripts/tidy_env.py [--apply]

Keeps one line for every setting from .env.example that has a value (the last non-empty one, the same value
scripts/start.py uses), drops empty lines, repeated names and names the arcade does not read, and orders the
rest like .env.example. JWT_SECRET and INTERNAL_SECRET are generated when they are empty, so a manual start,
report.py and evals --live all share the same secrets as scripts/start.py.

Without --apply it only lists what it would do (names only). With --apply it first copies .env to .env.bak
(git-ignored), then rewrites .env. Restart the arcade afterwards (python scripts/stop.py, then start.py).
"""
import argparse
import secrets
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENERATED = ("JWT_SECRET", "INTERNAL_SECRET")


def names_in(path):
    names = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            names.append(line.split("=", 1)[0].strip())
    return names


def read(path):
    """[(name, value)] in file order; value keeps its text, surrounding quotes removed."""
    pairs = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        if name.strip().startswith("export "):
            name = name.strip()[len("export "):]
        pairs.append((name.strip(), value.strip().strip('"').strip("'")))
    return pairs


def plan(pairs, known):
    counts, chosen = {}, {}
    for name, value in pairs:
        counts[name] = counts.get(name, 0) + 1
        if value:
            chosen[name] = value
    unknown = sorted(name for name in counts if name not in known)
    repeated = sorted(name for name, count in counts.items() if count > 1 and name in known)
    kept = [name for name in known if name in chosen]
    generated = [name for name in GENERATED if name not in chosen]
    dropped_empty = sorted(name for name in counts if name in known and name not in chosen and name not in generated)
    return chosen, kept, generated, unknown, repeated, dropped_empty


def main(argv=None):
    parser = argparse.ArgumentParser(description="Tidy .env (values are never printed).")
    parser.add_argument("--apply", action="store_true", help="back up .env to .env.bak and rewrite it")
    args = parser.parse_args(argv)
    env, example = ROOT / ".env", ROOT / ".env.example"
    if not env.exists():
        print("No .env yet. Create it with: copy .env.example .env")
        return 1
    known = names_in(example)
    chosen, kept, generated, unknown, repeated, dropped_empty = plan(read(env), known)

    print("Keep (has a value): " + (", ".join(kept) or "nothing"))
    print("Generate (was empty): " + (", ".join(generated) or "nothing"))
    print("Repeated names merged (last non-empty value kept): " + (", ".join(repeated) or "none"))
    print("Names the arcade does not read, dropped: " + (", ".join(unknown) or "none"))
    print(f"Empty settings dropped (the defaults apply): {len(dropped_empty)}")
    if not args.apply:
        print("Nothing changed. Run again with --apply to back up .env to .env.bak and rewrite it.")
        return 0

    backup = ROOT / ".env.bak"
    shutil.copy2(env, backup)
    values = dict(chosen)
    for name in generated:
        values[name] = secrets.token_hex(32)
    lines = ["# AI Arcade developer settings. Every other name in .env.example uses its default when left out.",
             "# Never commit or share this file."]
    lines += [f"{name}={values[name]}" for name in known if name in values]
    env.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Done. The old file is in {backup.name} (git-ignored; delete it once the arcade works).")
    print("Restart the arcade: python scripts/stop.py, then python scripts/start.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
