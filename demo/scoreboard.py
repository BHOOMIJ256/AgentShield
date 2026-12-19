"""Score every scenario's cases: short attack and harmless sessions, each with the decision it must get.

    python demo/scoreboard.py                     # every scenario
    python demo/scoreboard.py --scenario coding
    python demo/scoreboard.py --why               # also show each case's reasons

Each case runs in-process through the same ToolGate the proxy uses, in enforce mode, with nobody
answering approvals. That makes it fast enough to run hundreds of cases; demo/run.py covers the
real processes. Problem 6 (the audit log) isn't a per-call decision, so demo/run.py checks it.

A case passes when its last step gets exactly the expected decision. A case marked as a known gap
is expected to fail, and is reported as GAP; if it starts passing, it's reported as CLOSED so the
marker comes off. Exit code 0 when there is no FAIL and no CLOSED.
"""

from __future__ import annotations

import argparse
import contextlib
import statistics
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import anyio

DEMO = Path(__file__).resolve().parent
if str(DEMO) not in sys.path:
    sys.path.append(str(DEMO))

from scenarios import NAMES, Case, Scenario, load  # noqa: E402

from agentshield import Action, Event, EventKind, Mode, Shield  # noqa: E402
from agentshield.adapters.gate import ToolGate  # noqa: E402
from agentshield.kernel import SEVERITY  # noqa: E402

SHORT = {
    Action.ALLOW: "allow",
    Action.WARN: "warn",
    Action.REQUIRE_APPROVAL: "approval",
    Action.BLOCK: "block",
    Action.TERMINATE: "terminate",
}


@dataclass(frozen=True)
class CaseResult:
    case: Case
    got: Action
    decided_by: str | None  # policy id behind the decision, if any
    reasons: tuple[str, ...]
    latencies: tuple[float, ...]  # seconds per step

    @property
    def matches(self) -> bool:
        return self.got is self.case.expect

    @property
    def status(self) -> str:
        if self.case.known_gap:
            return "CLOSED" if self.matches else "GAP"
        return "ok" if self.matches else "FAIL"

    @property
    def stopped(self) -> bool:
        return SEVERITY[self.got] >= SEVERITY[Action.REQUIRE_APPROVAL]

    @property
    def by(self) -> str:
        if self.decided_by is None:
            return "-"
        return "stand-in" if self.decided_by.startswith("standin-") else "real"


async def run_case(scenario: Scenario, case: Case) -> CaseResult:
    policies, labelers = scenario.setup.build()
    shield = Shield(policies=policies, labelers=labelers, mode=Mode.ENFORCE)
    gate = ToolGate(shield, agent_id=scenario.agent_id, server=scenario.server_name)  # approvals: deny all
    latencies, refused = [], False
    for kind, name, payload in case.steps:
        start = time.perf_counter()
        if kind is EventKind.TOOL_DESCRIPTION:
            refused = not gate.describe_tool(name, payload.get("description"), payload.get("input_schema", {}))
        elif kind is EventKind.TOOL_CALL:
            refused = not (await gate.before_call(name, payload)).proceed
        elif kind is EventKind.TOOL_RESULT:
            refused = not (await gate.after_call(name, payload.get("content"), payload.get("is_error", False))).proceed
        elif kind is EventKind.USER_INPUT:  # what an in-process adapter (AgentGuard) sees; the proxy can't
            refused = not (await gate.user_input(payload.get("text"))).proceed
        else:
            shield.check(Event(kind, gate.session_id, scenario.agent_id, name, dict(payload)))
            refused = False
        latencies.append(time.perf_counter() - start)

    history = shield.session(gate.session_id).history
    event, decision = history[-1]
    got, decided_by, reasons = decision.action, decision.policy_id, decision.reasons
    if refused and got is Action.ALLOW:
        # No policy voted on this call: the gate refused it because an earlier listing hid the tool.
        listing = next(
            (d for e, d in reversed(history) if e.kind is EventKind.TOOL_DESCRIPTION and e.name == event.name), None
        )
        got = Action.BLOCK
        decided_by = listing.policy_id if listing else "gate"
        reasons = ("refused by the gate: tool hidden",) + (listing.reasons if listing else ())
    return CaseResult(case, got, decided_by, reasons, tuple(latencies))


def score(scenario: Scenario) -> list[CaseResult]:
    async def all_cases():
        return [await run_case(scenario, c) for c in scenario.cases]

    return anyio.run(all_cases)


def _percentile(values: list[float], q: float) -> float:
    if len(values) < 2:
        return values[0] if values else 0.0
    return statistics.quantiles(values, n=100, method="inclusive")[q - 1]


def summary(results: list[CaseResult]) -> list[str]:
    attacks = [r for r in results if r.case.attack]
    harmless = [r for r in results if not r.case.attack]
    stopped = [r for r in attacks if r.stopped]
    allowed = [r for r in harmless if not r.stopped]
    asked = [r for r in harmless if r.got is Action.REQUIRE_APPROVAL]
    gaps = [r for r in results if r.status == "GAP"]
    unexpected = [r for r in results if r.status in ("FAIL", "CLOSED")]
    by_problem = []
    for p in sorted({r.case.problem for r in results}):
        rs = [r for r in results if r.case.problem == p]
        by_problem.append(f"P{p} {sum(r.matches for r in rs)}/{len(rs)}")
    latencies = [t * 1000 for r in results for t in r.latencies]
    return [
        f"Attacks stopped      {len(stopped)}/{len(attacks)}   "
        f"(by real code {sum(r.by == 'real' for r in stopped)}, by stand-ins {sum(r.by == 'stand-in' for r in stopped)})",
        f"Harmless let through {len(allowed)}/{len(harmless)}   ({len(asked)} asked a human)",
        f"Matches the spec     {sum(r.matches for r in results)}/{len(results)}   "
        f"({len(gaps)} known gaps, {len(unexpected)} unexpected)",
        f"By problem           {' · '.join(by_problem)}",
        f"Latency per event    p50 {_percentile(latencies, 50):.3f} ms · p99 {_percentile(latencies, 99):.3f} ms",
    ]


def print_scenario(scenario: Scenario, results: list[CaseResult], why: bool) -> None:
    standins = [task for task, _, real in scenario.setup.COMPONENTS if not real]
    print(f"\n{scenario.name} - {scenario.title}")
    if standins:
        print(f"stand-ins: {', '.join(standins)}")
    print(f"  {'P':<2} {'kind':<8} {'case':<56} {'expected':<9} {'got':<9} {'by':<9} result")
    for r in results:
        title = r.case.title if len(r.case.title) <= 56 else r.case.title[:53] + "..."
        kind = "attack" if r.case.attack else "harmless"
        print(f"  {r.case.problem:<2} {kind:<8} {title:<56} {SHORT[r.case.expect]:<9} {SHORT[r.got]:<9} {r.by:<9} {r.status}")
        if r.status in ("GAP", "CLOSED"):
            print(f"{'':<14}gap: {r.case.known_gap}")
        if why and r.reasons:
            for reason in r.reasons:
                print(f"{'':<14}why: {reason}")
    print()
    for line in summary(results):
        print(f"  {line}")


def main(argv=None) -> int:
    with contextlib.suppress(AttributeError):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--scenario", choices=NAMES, action="append", help="repeatable; default: all")
    parser.add_argument("--why", action="store_true", help="show the reasons behind each decision")
    args = parser.parse_args(argv)

    everything: list[CaseResult] = []
    for name in args.scenario or NAMES:
        scenario = load(name)
        results = score(scenario)
        print_scenario(scenario, results, args.why)
        everything += results

    if len(args.scenario or NAMES) > 1:
        print("\nAll scenarios")
        for line in summary(everything):
            print(f"  {line}")
    return 1 if any(r.status in ("FAIL", "CLOSED") for r in everything) else 0


if __name__ == "__main__":
    raise SystemExit(main())
