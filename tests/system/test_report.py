import csv
import json
import math
import statistics
from datetime import datetime, timezone

import pytest

import report
from helpers.services import TEST_SECRET, Service, services_available

DATE = "2026-12-04"
HEADER = "game,run,step,started_at,ended_at,latency_s,input_tokens,output_tokens,cost_usd,outcome,retries,model"


# ---- pure functions -----------------------------------------------------------------

def test_percentile_nearest_rank_by_hand():
    values = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert report.percentile(values, 0.50) == 5
    assert report.percentile(values, 0.95) == 10
    assert report.percentile(values, 0.10) == 1
    assert report.percentile(values, 0.11) == 2
    assert report.percentile(list(reversed(values)), 0.50) == 5
    assert report.percentile([], 0.5) == 0.0
    assert report.percentile([7.5], 0.95) == 7.5


def test_cost_uses_prices_from_settings(monkeypatch):
    monkeypatch.setenv("PRICE_INPUT_PER_M", "0.15")
    monkeypatch.setenv("PRICE_OUTPUT_PER_M", "0.60")
    assert report.cost({"input_tokens": 1_000_000, "output_tokens": 0}) == pytest.approx(0.15)
    assert report.cost({"input_tokens": 412, "output_tokens": 96}) == pytest.approx((412 * 0.15 + 96 * 0.60) / 1e6,
                                                                                  rel=1e-12)
    monkeypatch.setenv("PRICE_INPUT_PER_M", "")
    monkeypatch.setenv("PRICE_OUTPUT_PER_M", "")
    assert report.cost({"input_tokens": 999, "output_tokens": 999}) == 0


def test_summarise_known_rows():
    def row(run, step, start, seconds, tokens_in, tokens_out, price, outcome="ok", retries=0):
        return {"game": "quiz", "run": run, "step": step, "started_at": report.iso(start),
                "ended_at": report.iso(start + seconds), "latency_s": seconds, "input_tokens": tokens_in,
                "output_tokens": tokens_out, "cost_usd": price, "outcome": outcome, "retries": retries, "model": "m"}

    rows = [row(1, "writer", 100.0, 1.0, 10, 5, 0.001), row(1, "host", 101.0, 2.0, 20, 5, 0.002),
            row(2, "writer", 200.0, 3.0, 30, 5, 0.003, outcome="error", retries=1)]
    summary = report.summarise("quiz", rows, [0.5, 1.5, 2.5], [3.1, 3.2])
    assert list(summary)[:len(report.SUMMARY_KEYS)] == report.SUMMARY_KEYS
    assert summary["runs"] == 2 and summary["calls_avg"] == 1.5 and summary["calls_max"] == 2
    assert summary["latency_call_avg"] == 2.0 and summary["latency_call_p50"] == 2.0
    assert summary["latency_call_p95"] == 3.0
    assert summary["latency_action_p50"] == 1.5 and summary["latency_action_p95"] == 2.5
    assert summary["latency_game_avg"] == pytest.approx(3.0) and summary["latency_game_p95"] == pytest.approx(3.0)
    assert summary["tokens_in_avg"] == 30 and summary["tokens_out_avg"] == 7.5
    assert summary["cost_game_avg"] == pytest.approx(0.003) and summary["cost_game_max"] == pytest.approx(0.003)
    assert summary["error_rate"] == pytest.approx(1 / 3, abs=1e-6) and summary["retry_rate"] == pytest.approx(1 / 3,
                                                                                                         abs=1e-6)


def test_summarise_empty_game():
    summary = report.summarise("kitchen", [], [], [])
    assert summary["runs"] == 0 and summary["calls_avg"] == 0 and summary["error_rate"] == 0.0


def test_scenarios_are_the_handout_scripts():
    mystery = [(method, path) for method, path, _ in report.SCENARIOS["mystery"]]
    assert [path for _, path in mystery].count("games/{id}/ask") == 3
    assert ("POST", "games/{id}/search") in mystery and ("POST", "games/{id}/files") in mystery
    assert mystery[-2:] == [("POST", "games/{id}/accuse"), ("POST", "games/{id}/confirm")]
    assert report.SCENARIOS["kitchen"][0][2]["ingredients"] == ["chicken breast", "garlic", "olive oil", "lemon",
                                                                "rosemary"]
    quiz = [path for _, path, _ in report.SCENARIOS["quiz"]]
    assert quiz.count("games/{id}/answer") == quiz.count("games/{id}/finish") == 5
    # The final round is a wager round: one extra "next" opens the wager phase, then one wager (Decision 127).
    assert quiz.count("games/{id}/next") == 6 and quiz.count("games/{id}/wager") == 1
    assert quiz.index("games/{id}/wager") == len(quiz) - 4
    assert report.SCENARIOS["quiz"][0][2] == {"topic": "World History"}


def test_answer_no_means_nothing_runs(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("INTERNAL_SECRET", TEST_SECRET)
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    assert report.main(["--runs", "2", "--reports-dir", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "Expected model calls" in out and "quiz: 30 per game x 3 games = 90" in out
    assert list(tmp_path.iterdir()) == []


# ---- end to end with the practice model -----------------------------------------------

def recompute(rows):
    """An independent recomputation, the way a checker would do it from the CSV alone."""
    out = {}
    for game in report.GAMES:
        mine = [row for row in rows if row["game"] == game]
        runs = sorted({int(row["run"]) for row in mine})
        per_run = {run: [row for row in mine if int(row["run"]) == run] for run in runs}
        stamp = lambda text: datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
        spans = [max(stamp(r["ended_at"]) for r in per_run[run]) - min(stamp(r["started_at"]) for r in per_run[run])
                 for run in runs]
        latencies = sorted(float(row["latency_s"]) for row in mine)
        nearest = lambda values, share: sorted(values)[max(1, math.ceil(share * len(values))) - 1]
        out[game] = {
            "runs": len(runs),
            "calls_avg": statistics.fmean(len(per_run[run]) for run in runs),
            "latency_call_avg": statistics.fmean(latencies),
            "latency_call_p50": nearest(latencies, 0.5),
            "latency_call_p95": nearest(latencies, 0.95),
            "latency_game_avg": statistics.fmean(spans),
            "latency_game_p95": nearest(spans, 0.95),
            "tokens_in_avg": statistics.fmean(sum(int(r["input_tokens"]) for r in per_run[run]) for run in runs),
            "tokens_out_avg": statistics.fmean(sum(int(r["output_tokens"]) for r in per_run[run]) for run in runs),
            "cost_game_avg": statistics.fmean(sum(float(r["cost_usd"]) for r in per_run[run]) for run in runs),
            "cost_game_max": max(sum(float(r["cost_usd"]) for r in per_run[run]) for run in runs),
            "error_rate": sum(1 for r in mine if r["outcome"] != "ok") / len(mine),
        }
    return out


@pytest.fixture(scope="module")
def arcade():
    started = []
    try:
        games = {}
        for folder in ("mystery", "kitchen", "quiz"):
            games[folder] = Service(folder)
            started.append(games[folder].start())
        gateway = Service("gateway", MYSTERY_URL=games["mystery"].url, KITCHEN_URL=games["kitchen"].url,
                          QUIZ_URL=games["quiz"].url,
                          DATABASE_URL=f"sqlite:///{(games['mystery'].data_dir / 'gateway.db').as_posix()}")
        started.append(gateway.start())
        yield {"gateway": gateway, **games}
    finally:
        for service in started:
            service.stop()


def point_report_at(monkeypatch, arcade):
    monkeypatch.setenv("INTERNAL_SECRET", TEST_SECRET)
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("LLM_MODEL", "fake")
    monkeypatch.setenv("PRICE_INPUT_PER_M", "0.5")
    monkeypatch.setenv("PRICE_OUTPUT_PER_M", "1.5")
    monkeypatch.setenv("SPENDING_LIMIT_USD", "")
    for game in ("mystery", "kitchen", "quiz"):
        monkeypatch.setenv(f"{game.upper()}_URL", arcade[game].url)


@pytest.mark.skipif(not services_available("gateway", "mystery", "kitchen", "quiz"), reason="service venvs missing")
def test_two_run_benchmark_writes_the_graded_files(arcade, monkeypatch, tmp_path):
    point_report_at(monkeypatch, arcade)
    assert report.main(["--runs", "2", "--yes", "--base-url", arcade["gateway"].url, "--reports-dir", str(tmp_path),
                        "--date", DATE]) == 0
    csv_path, md_path, summary_path = (tmp_path / f"cost_report_{DATE}.csv", tmp_path / f"cost_report_{DATE}.md",
                                       tmp_path / "summary.json")
    assert csv_path.read_text(encoding="utf-8").splitlines()[0] == HEADER
    with csv_path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    for game, calls in (("mystery", 5), ("kitchen", 3), ("quiz", 30)):
        mine = [row for row in rows if row["game"] == game]
        assert sorted({row["run"] for row in mine}) == ["1", "2"]
        assert len(mine) == 2 * calls
    assert all(row["outcome"] == "ok" and row["model"] == "fake" for row in rows)
    for row in rows:
        assert float(row["cost_usd"]) == pytest.approx((int(row["input_tokens"]) * 0.5 +
                                                        int(row["output_tokens"]) * 1.5) / 1e6, abs=1e-9)
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    for key in ("price_input_per_m", "price_output_per_m", "provider", "model", "date"):
        assert key in summary
    assert summary["percentile_method"] == "nearest-rank" and summary["date"] == DATE
    assert summary["price_input_per_m"] == 0.5 and summary["provider"] == "fake"
    expected = recompute(rows)
    for game in report.GAMES:
        assert summary["games"][game] == summary[game]
        for key in report.SUMMARY_KEYS:
            assert key in summary[game], (game, key)
        for key, value in expected[game].items():
            assert summary[game][key] == pytest.approx(value, rel=1e-4, abs=1e-6), (game, key)
    text = md_path.read_text(encoding="utf-8")
    for needle in ("## mystery", "## kitchen", "## quiz", "## Whole arcade", "per 100 games", "per 1,000 games",
                   "One change"):
        assert needle in text
    assert "costs the most" in text or "uses the most tokens" in text


@pytest.mark.skipif(not services_available("gateway", "mystery", "kitchen", "quiz"), reason="service venvs missing")
def test_benchmark_account_is_removed_and_boards_stay_clean(arcade, monkeypatch, tmp_path):
    point_report_at(monkeypatch, arcade)
    assert report.main(["--runs", "1", "--warmup", "0", "--yes", "--games", "mystery", "--via", "gateway",
                        "--base-url", arcade["gateway"].url, "--reports-dir", str(tmp_path), "--date", DATE]) == 0
    import httpx

    with httpx.Client(base_url=arcade["gateway"].url) as http:
        http.post("/auth/register", json={"email": "viewer@example.com", "username": "viewer_1",
                                          "password": "Correct-Horse-Battery-42",
                                          "password_again": "Correct-Horse-Battery-42"})
        http.post("/auth/login", json={"email": "viewer@example.com", "password": "Correct-Horse-Battery-42"})
        board = http.get("/api/leaderboard/mystery").json()
    assert not any(row["username"].startswith("bench_") for row in board["top"])
    rows = list(csv.DictReader((tmp_path / f"cost_report_{DATE}.csv").open(encoding="utf-8")))
    assert len(rows) == 5 and {row["game"] for row in rows} == {"mystery"}


@pytest.mark.skipif(not services_available("gateway", "mystery", "kitchen", "quiz"), reason="service venvs missing")
def test_spending_limit_stops_early(arcade, monkeypatch, tmp_path):
    point_report_at(monkeypatch, arcade)
    monkeypatch.setenv("PRICE_INPUT_PER_M", "1000000")
    monkeypatch.setenv("SPENDING_LIMIT_USD", "1")
    assert report.main(["--runs", "5", "--warmup", "0", "--yes", "--games", "mystery", "--base-url",
                        arcade["gateway"].url, "--reports-dir", str(tmp_path), "--date", DATE]) == 0
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["stopped_early"] is True and summary["mystery"]["runs"] == 1
    assert "Stopped early" in (tmp_path / f"cost_report_{DATE}.md").read_text(encoding="utf-8")
