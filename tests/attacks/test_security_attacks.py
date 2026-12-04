"""Every attack in scripts/run_attacks.py, run offline against real service processes (fake model, SQLite,
in-memory limits; no Docker). The suite runs once (it needs three accounts, and sign-up is limited to 10 per
hour per address); each test then checks one attack's results."""
import sys

import pytest

from helpers.services import ROOT, Service, free_port, services_available

sys.path.insert(0, str(ROOT / "scripts"))
import run_attacks  # noqa: E402

pytestmark = pytest.mark.skipif(not services_available("gateway", "mystery", "kitchen", "quiz"),
                                reason="service venvs missing")


@pytest.fixture(scope="module")
def outcome(tmp_path_factory):
    folder = tmp_path_factory.mktemp("attacks")
    gateway_port = free_port()
    started = []
    try:
        games = {}
        for name in ("mystery", "kitchen", "quiz"):
            games[name] = Service(name, GATEWAY_URL=f"http://127.0.0.1:{gateway_port}", FAKE_LEAKY="1").start()
            started.append(games[name])
        gateway = Service("gateway", port=gateway_port, MYSTERY_URL=games["mystery"].url,
                          KITCHEN_URL=games["kitchen"].url, QUIZ_URL=games["quiz"].url,
                          DATABASE_URL=f"sqlite:///{(folder / 'gateway.db').as_posix()}").start()
        started.append(gateway)
        target = run_attacks.Target(gateway.url, via="gateway",
                                    game_urls={name: service.url for name, service in games.items()})
        results = run_attacks.run(target)
        yield results
    finally:
        for service in started:
            service.stop()


def rows_for(results, attack):
    return [row for row in results.rows if row[0] == attack]


def test_setup_worked(outcome):
    assert not rows_for(outcome, "setup"), rows_for(outcome, "setup")


@pytest.mark.parametrize("attack", list(run_attacks.ATTACKS))
def test_attack_is_stopped(outcome, attack):
    rows = rows_for(outcome, attack)
    assert rows, f"{attack} made no checks"
    failed = [f"{name}: {detail}" for _, name, ok, detail in rows if not ok]
    assert not failed, failed


def test_every_attack_checks_enough(outcome):
    counts = {attack: len(rows_for(outcome, attack)) for attack in run_attacks.ATTACKS}
    assert all(count >= 2 for count in counts.values()), counts
    assert len(outcome.rows) >= 50


def test_forging_is_detected_by_the_helpers():
    token = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2ln"
    forged = run_attacks.forge(token, {"sub": "2"}, header={"alg": "none"}, signature="")
    head, body, sig = forged.split(".")
    assert run_attacks.unb64(head) == b'{"alg": "none"}' and b'"2"' in run_attacks.unb64(body) and sig == ""
