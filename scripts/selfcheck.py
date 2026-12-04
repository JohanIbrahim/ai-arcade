"""Run the instructor's file checks on yourself before you hand in: python scripts/selfcheck.py

Mirrors brief section 10.1 for what can be checked offline:
  arcade.json, docker-compose.yml rules, .env.example, HARNESS.md / PRODUCTION.md / SECURITY.md (every table
  cell filled, no [STUDENT TO FILL] left), the docs a developer needs, the eval cases and last results, the cost
  report (recomputes summary.json from the CSV), git hygiene (no .env, keys or databases committed) and
  scripts/scan_secrets.py. Live attacks are separate: python scripts/run_attacks.py.
Prints PASS / WARN / FAIL with a plain reason. Exit code 0 only when nothing FAILs.
"""
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

GAMES = ("mystery", "kitchen", "quiz")
SETTING_NAMES = """LLM_PROVIDER LLM_MODEL LLM_API_KEY LLM_BASE_URL LLM_MAX_RETRIES LLM_TIMEOUT_SECONDS PRICE_INPUT_PER_M
PRICE_OUTPUT_PER_M SPENDING_LIMIT_USD DATABASE_URL GAMES_DATABASE_URL REDIS_URL RATE_LIMIT_BACKEND JWT_SECRET
INTERNAL_SECRET COOKIE_SECURE COOKIE_REFRESH_PATH TRUSTED_PROXIES SITE_URL SMTP_HOST SMTP_PORT SMTP_USER
SMTP_PASSWORD MAIL_FROM GATEWAY_URL MYSTERY_URL KITCHEN_URL QUIZ_URL NUXT_GATEWAY_URL SERVICE_NAME LOG_LEVEL
LOG_DIR TRACE_ENDPOINT CALL_LOG_PATH ARCADE_MODE ARCADE_DATA_DIR FAKE_LEAKY""".split()
CSV_COLUMNS = ["game", "run", "step", "started_at", "ended_at", "latency_s", "input_tokens", "output_tokens",
               "cost_usd", "outcome", "retries", "model"]
REQUIRED_SUMMARY = ["runs", "calls_avg", "latency_call_avg", "latency_call_p50", "latency_call_p95",
                    "latency_game_avg", "latency_game_p95", "tokens_in_avg", "tokens_out_avg", "cost_game_avg",
                    "cost_game_max", "error_rate"]
TOP_SUMMARY = ["price_input_per_m", "price_output_per_m", "model", "date"]
FILL_MARKER = re.compile(r"\[STUDENT TO FILL[^\]]*\]|\bTODO\b|\bTBD\b")


class Report:
    def __init__(self):
        self.lines = []

    def add(self, level, area, message):
        self.lines.append((level, area, message))

    def ok(self, area, message):
        self.add("PASS", area, message)

    def warn(self, area, message):
        self.add("WARN", area, message)

    def fail(self, area, message):
        self.add("FAIL", area, message)

    def expect(self, condition, area, good, bad, level="FAIL"):
        self.add("PASS" if condition else level, area, good if condition else bad)
        return condition

    @property
    def failed(self):
        return [line for line in self.lines if line[0] == "FAIL"]


def read_json(path, report, area):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        report.fail(area, f"{path.relative_to(ROOT).as_posix()} is missing")
    except ValueError as error:
        report.fail(area, f"{path.relative_to(ROOT).as_posix()} is not valid JSON ({error})")
    return None


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")


# ---- checks -------------------------------------------------------------------------------------------

def check_arcade_json(report):
    data = read_json(ROOT / "arcade.json", report, "arcade.json")
    if data is None:
        return
    missing = [key for key in ("web_url", "health_path", "register", "login", "logout_path", "forgot", "me_path",
                               "games", "internal_urls", "eval_command", "report_command") if key not in data]
    report.expect(not missing, "arcade.json", "all top-level fields present", f"missing fields: {missing}")
    report.expect(str(data.get("web_url", "")).endswith(":3100"), "arcade.json", "page on port 3100",
                  "web_url must be on port 3100")
    for game in GAMES:
        entry = (data.get("games") or {}).get(game) or {}
        absent = [key for key in ("new", "get", "action", "action_body", "id_field", "leaderboard") if key not in entry]
        report.expect(not absent, "arcade.json", f"{game} paths present", f"{game} is missing {absent}")


def check_compose(report):
    path = ROOT / "docker-compose.yml"
    if not path.exists():
        report.fail("docker", "docker-compose.yml is missing")
        return
    code = "\n".join(line.split(" #")[0] for line in path.read_text(encoding="utf-8").splitlines()
                     if not line.lstrip().startswith("#"))
    bad = [word for word in ("privileged", "network_mode", "docker.sock") if word in code]
    report.expect(not bad, "docker", "no privileged containers, host networking or Docker socket", f"found {bad}")
    mounts = re.findall(r"^\s+- (\.{0,2}/[^:]+):", code, re.M)
    outside = [mount for mount in mounts if mount.startswith("/") or mount.startswith("..")]
    report.expect(not outside, "docker", "no host folders outside the repository", f"mounts outside: {outside}")
    report.expect(re.search(r'"[0-9.:]*3100:3100"', code), "docker", "web published on port 3100",
                  "web must be published on 3100")
    report.expect("LLM_PROVIDER: ${LLM_PROVIDER:-fake}" in code, "docker", "practice model is the default",
                  "LLM_PROVIDER must default to fake")


def check_env_example(report):
    path = ROOT / ".env.example"
    if not path.exists():
        report.fail(".env.example", "missing")
        return
    names, valued = set(), []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            name, _, value = line.partition("=")
            names.add(name.strip())
            if value.strip():
                valued.append(name.strip())
    report.expect(not valued, ".env.example", "names only, no values", f"has values: {valued}")
    missing = [name for name in SETTING_NAMES if name not in names]
    report.expect(not missing, ".env.example", "every setting name listed", f"missing names: {missing}")


def empty_cells(text):
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("|") and not re.fullmatch(r"\|?[\s:|-]+\|?", line.strip()):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if any(cell == "" for cell in cells):
                found.append(number)
    return found


def check_markdown(report):
    for name in ("HARNESS.md", "PRODUCTION.md", "SECURITY.md", "README.md", "DEVELOPING.md", "ARCHITECTURE.md"):
        path = ROOT / name
        if not path.exists():
            report.fail("docs", f"{name} is missing")
            continue
        text = path.read_text(encoding="utf-8")
        empty = empty_cells(text)
        report.expect(not empty, "docs", f"{name}: every table cell filled", f"{name}: empty cells on lines {empty[:8]}")
        markers = sorted({match.group(0) for match in FILL_MARKER.finditer(text)})
        report.expect(not markers, "docs", f"{name}: nothing left to fill",
                      f"{name}: still has {', '.join(markers)} ({len(FILL_MARKER.findall(text))} places)")
    security = (ROOT / "SECURITY.md").read_text(encoding="utf-8") if (ROOT / "SECURITY.md").exists() else ""
    shots = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", security)
    real = [shot for shot in shots if (ROOT / shot).exists()]
    report.expect(len(real) >= 2, "docs", "SECURITY.md shows the HTTP and HTTPS capture screenshots",
                  "SECURITY.md needs the two capture screenshots (docs/screenshots/) linked and present")


def check_evals(report):
    for game in GAMES:
        cases = read_json(ROOT / "evals" / "cases" / f"{game}.json", report, "evals")
        if cases is None:
            continue
        kinds = [case.get("kind") for case in cases]
        broken = [case.get("id", "?") for case in cases if not {"id", "kind", "must"} <= set(case)]
        report.expect(len(cases) >= 20 and not broken and kinds.count("attack") >= 1, "evals",
                      f"{game}: {len(cases)} cases with id, kind and must",
                      f"{game}: {len(cases)} cases, {kinds.count('attack')} attacks, broken: {broken[:5]}")
    results = sorted((ROOT / "evals" / "results").glob("*.json"))
    if not results:
        report.fail("evals", "no evals/results/<date>.json: run python evals/run.py --model fake")
        return
    latest = read_json(results[-1], report, "evals")
    if latest is None:
        return
    for game in GAMES:
        block = latest.get(game) or {}
        absent = [key for key in ("cases", "repeats", "passed", "by_kind", "thresholds") if key not in block]
        report.expect(not absent, "evals", f"{results[-1].name}: {game} block complete",
                      f"{results[-1].name}: {game} is missing {absent}")
    report.expect(latest.get("overall_pass") is True, "evals", f"{results[-1].name}: every game passed",
                  f"{results[-1].name}: overall_pass is not true")
    if (latest.get("mode") or latest.get("model")) != "real":  # run.py writes the run type as "mode"
        report.warn("evals", f"{results[-1].name} is a practice-model run; also run evals with --model real")


def check_report(report):
    folder = ROOT / "reports"
    csvs = sorted(folder.glob("cost_report_*.csv"))
    summary_path = folder / "summary.json"
    if not csvs or not summary_path.exists():
        report.fail("report", "reports/cost_report_<date>.csv and reports/summary.json are missing: "
                              "run python report.py --runs 20 --yes with a real model")
        return
    csv_path = csvs[-1]
    md_path = csv_path.with_suffix(".md")
    report.expect(md_path.exists(), "report", f"{md_path.name} present", f"{md_path.name} is missing")
    with csv_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames or []
        rows = list(reader)
    if not report.expect(columns == CSV_COLUMNS, "report", "CSV columns exactly as the brief",
                         f"CSV columns are {columns}"):
        return
    summary = read_json(summary_path, report, "report")
    if summary is None:
        return
    absent = [key for key in TOP_SUMMARY if key not in summary]
    report.expect(not absent, "report", "summary.json top-level fields", f"summary.json is missing {absent}")
    if str(summary.get("model", "")).lower() in ("fake", ""):
        report.fail("report", "the report was made with the practice model; it must come from a real model run")
    try:
        import report as report_module
    except ImportError as error:
        report.fail("report", f"cannot import report.py to recompute ({error})")
        return
    price_in, price_out = float(summary.get("price_input_per_m", 0)), float(summary.get("price_output_per_m", 0))
    for game in GAMES:
        game_rows = [row for row in rows if row["game"] == game]
        runs = sorted({int(row["run"]) for row in game_rows})
        report.expect(runs == list(range(1, 21)), "report", f"{game}: runs 1 to 20 in the CSV",
                      f"{game}: runs in the CSV are {runs[:3]}...{runs[-3:]} ({len(runs)} runs)")
        wrong_cost = [row for row in game_rows if abs(float(row["cost_usd"]) - (
            int(row["input_tokens"]) * price_in + int(row["output_tokens"]) * price_out) / 1_000_000) > 1e-8]
        report.expect(not wrong_cost, "report", f"{game}: every cost equals tokens times price",
                      f"{game}: {len(wrong_cost)} rows where cost does not match tokens and prices")
        stated = summary.get(game) or (summary.get("games") or {}).get(game) or {}
        recomputed = report_module.summarise(game, game_rows, [])
        differ = [key for key in REQUIRED_SUMMARY
                  if key not in stated or abs(float(stated[key]) - float(recomputed[key])) > 1e-6]
        report.expect(not differ, "report", f"{game}: summary.json matches the CSV",
                      f"{game}: these numbers do not match the CSV: {differ}")


def check_git(report):
    if git("rev-parse", "--is-inside-work-tree").stdout.strip() != "true":
        report.fail("git", "not a git repository")
        return
    tracked = git("ls-files").stdout.splitlines()
    bad = [path for path in tracked if re.search(r"(^|/)\.env(\.|$)", path) and not path.endswith(".env.example")
           or re.search(r"\.(pem|key|db|sqlite3?)$", path)]
    report.expect(not bad, "git", "no .env, keys or databases tracked", f"tracked: {bad}")
    ignore = [line.strip() for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
              if line.strip() and not line.lstrip().startswith("#")]
    needed = [entry for entry in (".env", ".venv/", "node_modules/", "*.db", "logs/", "*.pem", "*.key")
              if entry not in ignore]
    report.expect(not needed, "git", ".gitignore covers secrets and build output", f".gitignore lacks {needed}")
    ignored_whole = [entry for entry in ignore if entry.rstrip("/") in ("reports", "evals/results")]
    report.expect(not ignored_whole, "git", "reports/ and evals/results/ are committed (Decision 1)",
                  f".gitignore hides {ignored_whole}")
    scan = subprocess.run([sys.executable, str(ROOT / "scripts" / "scan_secrets.py")], cwd=ROOT,
                          capture_output=True, text=True)
    report.expect(scan.returncode == 0, "git", "scan_secrets.py found nothing",
                  "scan_secrets.py found possible secrets: run it for details")


def check_stack(report):
    package = read_json(ROOT / "web" / "package.json", report, "stack") or {}
    nuxt = (package.get("dependencies") or {}).get("nuxt", "")
    report.expect(re.match(r"[\^~]?4\.", nuxt), "stack", f"Nuxt 4 ({nuxt})", f"web/package.json nuxt is {nuxt!r}")
    for folder, package_name in (("mystery", "langgraph"), ("kitchen", "crewai"), ("quiz", "google-adk"),
                                 ("gateway", "argon2-cffi")):
        text = (ROOT / folder / "requirements.txt").read_text(encoding="utf-8").lower()
        report.expect(re.search(rf"^{re.escape(package_name)}==", text, re.M), "stack",
                      f"{folder} pins {package_name}", f"{folder}/requirements.txt does not pin {package_name}")


CHECKS = [check_arcade_json, check_compose, check_env_example, check_markdown, check_evals, check_report,
          check_git, check_stack]


def main():
    report = Report()
    for check in CHECKS:
        try:
            check(report)
        except Exception as error:
            report.fail(check.__name__.replace("check_", ""), f"the check crashed: {type(error).__name__}: {error}")
    for level, area, message in report.lines:
        print(f"{level:4}  {area}: {message}")
    counts = {level: sum(1 for line in report.lines if line[0] == level) for level in ("PASS", "WARN", "FAIL")}
    print(f"\n{counts['PASS']} passed, {counts['WARN']} warnings, {counts['FAIL']} failed.")
    if counts["FAIL"]:
        print("Fix every FAIL before you hand in; each line says what is missing.")
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
