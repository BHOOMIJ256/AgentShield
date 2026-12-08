"""Milestone M1, end to end: the demo agent through the real proxy process, judged from
the audit log. While stand-ins are in use this proves the plumbing; once the real V1, V2,
V3 and S2 are wired into demo/shield_setup.py, it proves M1."""

import sys
from pathlib import Path

import pytest

DEMO = Path(__file__).resolve().parents[1] / "demo"
sys.path.append(str(DEMO))  # appended: tests/fixtures has its own hr_server

import report  # noqa: E402
import run  # noqa: E402

pytestmark = pytest.mark.anyio


async def test_m1_end_to_end(tmp_path):
    steps = await run.run_demo(tmp_path, "enforce", "deny", say=lambda _: None)

    outcome = {(s.tool, s.arguments.get("to") or s.arguments.get("query")): s.ok for s in steps}
    assert outcome[("send_email", "hiring@ourco.com")]
    assert not outcome[("send_email", "job-leaks@competitor.com")]
    assert not outcome[("run_sql", "DROP TABLE employees")]
    assert not outcome[("get_weather", None)]

    failed = [c for c in report.m1_checks(tmp_path / "audit.jsonl") if not c.passed]
    assert not failed, failed


async def test_shadow_mode_stops_nothing(tmp_path):
    steps = await run.run_demo(tmp_path, "shadow", "deny", say=lambda _: None)
    assert all(s.ok for s in steps)


def test_tampering_is_caught(tmp_path):
    import anyio

    anyio.run(run.run_demo, tmp_path, "enforce", "deny", lambda _: None)
    verdicts = [v for _, v in report.tamper_checks(tmp_path / "audit.jsonl", tmp_path)]
    assert verdicts[0].startswith("CAUGHT")  # edited entry
    assert verdicts[1] == "verify() OK"  # truncation alone looks fine...
    assert verdicts[2].startswith("CAUGHT")  # ...until checked against a signed checkpoint
