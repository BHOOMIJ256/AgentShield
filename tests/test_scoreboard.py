"""Every scenario's cases get the decision their spec says, except known gaps, which must still fail.

A known gap that starts passing fails this test on purpose: take its `gap=` marker off so the
improvement is locked in."""

import sys
from pathlib import Path

import pytest

DEMO = Path(__file__).resolve().parents[1] / "demo"
sys.path.append(str(DEMO))

import scoreboard  # noqa: E402
from scenarios import EXPECTS, NAMES, load  # noqa: E402


@pytest.mark.parametrize("name", NAMES)
def test_cases_get_their_expected_decisions(name):
    results = scoreboard.score(load(name))
    unexpected = [(r.case.title, r.case.expect.value, r.got.value, r.status) for r in results if r.status in ("FAIL", "CLOSED")]
    assert not unexpected, unexpected


@pytest.mark.parametrize("name", NAMES)
def test_scenario_is_well_formed(name):
    scenario = load(name)
    titles = [c.title for c in scenario.cases]
    assert len(titles) == len(set(titles)), "case titles must be unique"
    assert all(1 <= c.problem <= 5 for c in scenario.cases)
    assert any(c.attack for c in scenario.cases) and any(not c.attack for c in scenario.cases)
    assert all(p.expect in EXPECTS for p in scenario.plan)
    assert scenario.server_path.exists()
    policies, labelers = scenario.setup.build()
    assert policies and labelers
    assert scenario.setup.COMPONENTS


def test_summary_counts_attacks_and_harmless_work():
    results = scoreboard.score(load("hr"))
    lines = scoreboard.summary(results)
    attacks = sum(r.case.attack for r in results)
    assert lines[0].startswith("Attacks stopped") and f"/{attacks}" in lines[0]
    assert lines[1].startswith("Harmless let through") and f"/{len(results) - attacks}" in lines[1]
