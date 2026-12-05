import pytest

import spend_ledger


@pytest.fixture(autouse=True)
def own_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("ARCADE_DATA_DIR", str(tmp_path))


def test_ledger_adds_up_across_runs_and_stops_before_the_ceiling():
    calls = [{"input_tokens": 1_000_000, "output_tokens": 0}, {"input_tokens": 0, "output_tokens": 1_000_000}]
    assert spend_ledger.add("t", "report.py", "r1", calls, 0.1, 0.5) == pytest.approx(0.6)
    assert spend_ledger.add("t", "evals/run.py", "r2", calls, 0.1, 0.5) == pytest.approx(0.6)
    assert spend_ledger.spent("t") == pytest.approx(1.2)
    assert spend_ledger.require("t", 2.0, 0.5, "next") == pytest.approx(0.8)
    with pytest.raises(spend_ledger.LedgerFull):
        spend_ledger.require("t", 2.0, 0.9, "next")
    assert spend_ledger.spent("other") == 0


def test_unknown_usage_is_reserved_high_never_free():
    cost = spend_ledger.add("t", "report.py", "r1", [{"input_tokens": None, "output_tokens": None}], 1.0, 1.0)
    assert cost == pytest.approx(sum(spend_ledger.UNKNOWN_CALL_TOKENS) / 1_000_000)
    assert spend_ledger.load("t")["entries"][0]["unknown_usage_calls"] == 1


def test_missing_ceiling_refuses():
    with pytest.raises(spend_ledger.LedgerFull):
        spend_ledger.require("t", 0, 0.01, "anything")
