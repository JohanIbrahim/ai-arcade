"""Look for secrets in the repository before you push: python scripts/scan_secrets.py

Checks the files git would publish (tracked plus new, not ignored) and every commit in the history for:
- secret files: .env (anything but .env.example), *.pem, *.key, *.db, *.sqlite, id_rsa
- private keys: "-----BEGIN ... PRIVATE KEY-----"
- real API key shapes: OpenAI/OpenRouter sk-..., Anthropic sk-ant-..., Google AIza..., GitHub ghp_/github_pat_,
  AWS AKIA..., Slack xox.-...
- hard-coded secrets: NAME_SECRET / API_KEY / PASSWORD = "<long literal>" in code
- values in .env.example (it must hold names only)
Ignored files (like your real .env) are never opened. Matches are shown masked, never in full.
Exit code 0 = clean, 1 = something found, 2 = not a git repository.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SECRET_FILE = re.compile(r"(^|/)(\.env(\..+)?|id_rsa|id_ed25519)$|\.(pem|key|db|sqlite3?|p12|pfx)$", re.I)
ALLOWED_FILES = {".env.example"}
KEY_PATTERNS = {
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----"),
    "Anthropic key": re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}"),
    "OpenAI-style key": re.compile(r"\bsk-(?:proj-|or-v1-|svcacct-)?[A-Za-z0-9_\-]{20,}"),
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    "GitHub token": re.compile(r"\b(?:ghp|gho|ghs|ghu)_[A-Za-z0-9]{36}\b|\bgithub_pat_[A-Za-z0-9_]{60,}"),
    "AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "Slack token": re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"),
}
HARDCODED = re.compile(
    r"""\b([A-Z0-9_]*(?:SECRET|API_KEY|PASSWORD|TOKEN)[A-Z0-9_]*)\s*[:=]\s*["']([^"'\s]{16,})["']""")
# Placeholders and test values that are allowed to look like secrets.
HARMLESS = re.compile(r"test|fake|example|canary|dummy|placeholder|changeme|x{6,}|your[-_]|abcdefgh|0123456789|<|\{|\$",
                      re.I)
# Test folders hold made-up account passwords on purpose; key-shaped strings are still checked there.
TEST_PATH = re.compile(r"(^|/)tests?/|(^|/)test_[^/]+\.py$|conftest\.py$")
SKIP_CONTENT = re.compile(r"(^|/)(package-lock\.json|.*\.(png|jpg|jpeg|gif|ico|pdf|woff2?|ttf))$", re.I)


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")


def mask(value):
    value = value.strip()
    return value[:6] + "..." + f"({len(value)} chars)" if len(value) > 8 else "***"


def scan_text(text, where):
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        for name, pattern in KEY_PATTERNS.items():
            for match in pattern.finditer(line):
                if name == "OpenAI-style key" and match.group(0).startswith("sk-ant-"):
                    continue
                if not HARMLESS.search(match.group(0)):
                    found.append(f"{where}:{number}: {name} {mask(match.group(0))}")
        for match in HARDCODED.finditer(line):
            if TEST_PATH.search(where.split()[-1].split(":")[0]):
                continue
            if not HARMLESS.search(match.group(2)) and not HARMLESS.search(match.group(1)):
                found.append(f"{where}:{number}: hard-coded {match.group(1)} {mask(match.group(2))}")
    return found


def scan_env_example():
    path = ROOT / ".env.example"
    if not path.exists():
        return [".env.example is missing"]
    found = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip() and not line.lstrip().startswith("#"):
            name, sep, value = line.partition("=")
            if not sep:
                found.append(f".env.example:{number}: not NAME= form")
            elif value.strip():
                found.append(f".env.example:{number}: {name.strip()} has a value; leave it empty")
    return found


def working_tree():
    tracked = git("ls-files", "-z").stdout.split("\0")
    new = git("ls-files", "-z", "--others", "--exclude-standard").stdout.split("\0")
    return sorted({path for path in tracked + new if path})


def scan_tree():
    found = []
    for path in working_tree():
        if SECRET_FILE.search(path) and Path(path).name not in ALLOWED_FILES:
            found.append(f"{path}: secret file would be committed")
            continue
        full = ROOT / path
        if SKIP_CONTENT.search(path) or not full.is_file() or full.stat().st_size > 2_000_000:
            continue
        found += scan_text(full.read_text(encoding="utf-8", errors="replace"), path)
    return found


def scan_history():
    found = []
    names = git("log", "--all", "--pretty=format:", "--name-only", "--diff-filter=A")
    for path in sorted({line.strip() for line in names.stdout.splitlines() if line.strip()}):
        if SECRET_FILE.search(path) and Path(path).name not in ALLOWED_FILES:
            found.append(f"history: {path} was committed at some point (remove it from history and rotate it)")
    log = git("log", "--all", "-p", "--no-color", "--no-ext-diff", "--pretty=format:@@commit %h")
    commit, path = "?", "?"
    added = []
    for line in log.stdout.splitlines():
        if line.startswith("@@commit "):
            commit = line.split()[1]
        elif line.startswith("+++ b/"):
            path = line[6:]
        elif line.startswith("+") and not line.startswith("+++") and not SKIP_CONTENT.search(path):
            added.append((commit, path, line[1:]))
    seen = set()
    for commit, path, line in added:
        for hit in scan_text(line, f"history {commit} {path}"):
            key = hit.split(": ", 1)[1] + path
            if key not in seen:
                seen.add(key)
                found.append(hit)
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description="Scan the working tree and git history for secrets.")
    parser.add_argument("--no-history", action="store_true", help="only scan the files in the working tree")
    args = parser.parse_args(argv)
    if git("rev-parse", "--is-inside-work-tree").stdout.strip() != "true":
        print("Not a git repository.")
        return 2
    found = scan_env_example() + scan_tree() + ([] if args.no_history else scan_history())
    if found:
        print(f"Possible secrets found ({len(found)}):")
        for item in found:
            print("  " + item)
        print("A real key that was ever committed must be revoked at the provider, not just deleted.")
        return 1
    print("No secrets found in the working tree" + ("." if args.no_history else " or the git history."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
