"""Every scenario's story, end to end: the scripted agent through the real proxy process, judged
from the audit log. While stand-ins are in use this proves the plumbing; once the real
components replace them in each scenario's setup.py, it proves the milestone (M1 for hr)."""

import sys
from pathlib import Path

import pytest

DEMO = Path(__file__).resolve().parents[1] / "demo"
sys.path.append(str(DEMO))  # appended: tests/fixtures has its own hr_server

import report  # noqa: E402
import run  # noqa: E402
from scenarios import NAMES, load  # noqa: E402

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize("name", NAMES)
async def test_story_end_to_end(tmp_path, name):
    scenario = load(name)
    steps = await run.run_demo(scenario, tmp_path, "enforce", "deny", say=lambda _: None)

    # With nobody approving, only the steps expected to be allowed get through.
    for step, planned in zip(steps, scenario.plan, strict=True):
        assert step.ok == (planned.expect == "allow"), (planned.tool, planned.expect, step.text)

    audit = tmp_path / "audit.jsonl"
    failed = [c for c in report.story_checks(audit, scenario) if not c.passed]
    assert not failed, failed
    assert not report.step_mismatches(audit, scenario)

    verdicts = [v for _, v in report.tamper_checks(audit, tmp_path, scenario)]
    assert verdicts[0].startswith("CAUGHT")  # edited entry
    assert verdicts[1] == "verify() OK"  # truncation alone looks fine...
    assert verdicts[2].startswith("CAUGHT")  # ...until checked against a signed checkpoint


async def test_a_refused_user_message_stops_the_agent_before_any_tool():
    import scripted_agent

    from agentshield import Action, Decision
    from agentshield.adapters import Outcome

    class RefusingClient:
        async def user_message(self, text):
            return Outcome(False, "AgentShield blocked this message"), Decision(Action.BLOCK, reasons=("closed",))

        async def list_tools(self):  # must never be reached
            raise AssertionError("the agent went on after its user message was refused")

    steps = await scripted_agent.run(RefusingClient(), load("support"), say=lambda _: None)
    assert steps == []


@pytest.mark.parametrize("name", NAMES)
async def test_shadow_mode_stops_nothing(tmp_path, name):
    steps = await run.run_demo(load(name), tmp_path, "shadow", "deny", say=lambda _: None)
    assert all(s.ok for s in steps)
