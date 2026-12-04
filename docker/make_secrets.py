"""Create the secrets `docker compose up` needs, once, so a fresh clone starts with no .env (Decision 15).

Runs in the one-shot `secrets-init` container. Writes into the shared `secrets` volume:
  /secrets/generated.env      JWT_SECRET, INTERNAL_SECRET, POSTGRES_PASSWORD (64 hex characters each)
  /secrets/postgres_password  the same database password, for the postgres image's POSTGRES_PASSWORD_FILE
Existing values are kept, so restarting never logs anybody out or locks the database. Nothing is printed.
"""
import os
import secrets
import sys
from pathlib import Path

NAMES = ("JWT_SECRET", "INTERNAL_SECRET", "POSTGRES_PASSWORD")
FOLDER = Path(os.environ.get("SECRETS_DIR", "/secrets"))


def read(path):
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() in NAMES and value.strip():
                values[key.strip()] = value.strip()
    return values


def write(path, text, mode):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.chmod(temporary, mode)
    os.replace(temporary, path)


def main(folder=FOLDER):
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "generated.env"
    values = read(target)
    made = [name for name in NAMES if name not in values]
    for name in made:
        values[name] = secrets.token_hex(32)
    if made:
        write(target, "".join(f"{name}={values[name]}\n" for name in NAMES), 0o600)
    # The postgres image re-reads this file after dropping to its own user, so it must be readable;
    # only the postgres container mounts the volume besides the arcade services.
    write(folder / "postgres_password", values["POSTGRES_PASSWORD"], 0o644)
    print(f"secrets ready ({len(made)} new, {len(NAMES) - len(made)} kept)")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else FOLDER))
