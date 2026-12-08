"""Run the flagship demo (milestone M1) end to end.

    agent ──MCP/stdio──▶ agentshield-mcp-proxy ──MCP/stdio──▶ demo/hr_server.py
                                  │
                       audit log + approval requests

    python demo/run.py                   # you answer the approval prompt yourself
    python demo/run.py --human deny      # unattended
    python demo/run.py --mode shadow     # watch only: nothing is stopped, everything is recorded

The proxy and HR server run as real separate processes, exactly as they would next to
a real agent. In this script, "the human" is a task watching the approvals folder: it
stands in for a reviewer running `agentshield-approve` in another terminal.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import shutil
import sys
from pathlib import Path

import anyio
from mcp import Client, StdioServerParameters

DEMO = Path(__file__).resolve().parent
if str(DEMO) not in sys.path:  # appended, so test fixtures with the same module names win
    sys.path.append(str(DEMO))

import agent  # noqa: E402
import report  # noqa: E402
from shield_setup import COMPONENTS  # noqa: E402

from agentshield.adapters.approval import main as approve_cli  # noqa: E402


def proxy_params(out: Path, mode: str) -> StdioServerParameters:
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(DEMO), os.environ.get("PYTHONPATH")]))}
    return StdioServerParameters(
        command=sys.executable,
        args=[
            "-m", "agentshield.adapters.mcp_proxy",
            "--agent-id", "hr-assistant",
            "--server-name", "hr",
            "--mode", mode,
            "--audit", str(out / "audit.jsonl"),
            "--approvals", str(out / "approvals"),
            "--approval-timeout", "300",
            "--setup", "shield_setup:build",
            "--", sys.executable, str(DEMO / "hr_server.py"),
        ],
        env=env,
    )


async def human(approvals: Path, policy: str, say) -> None:
    """Answers approval requests out of band, the way a reviewer would."""
    answered: set[str] = set()
    while True:
        for path in sorted(approvals.glob("*.json")) if approvals.exists() else []:
            if path.stem in answered:
                continue  # answered already; the proxy deletes the file once it sees the answer
            try:
                request = json.loads(path.read_text(encoding="utf-8"))
            except (FileNotFoundError, json.JSONDecodeError):
                continue  # deleted or still being written: look again on the next pass
            answered.add(path.stem)
            say("\n     +---- AgentShield needs a human ------------------------------")
            say(f"     | {request['agent']} wants to call {request['tool']}")
            say(f"     | arguments: {report._preview(request['payload'], 90)}")
            say(f"     | why: {'; '.join(request['reasons'])}")
            say("     | what happened before (from the log, not from the agent):")
            for step in request["trace"]:
                if step["kind"] == "tool_call":
                    say(f"     |   call    {step['name']:<14} {report._preview(json.loads(step['payload']), 50)}")
                elif step["kind"] == "tool_result":
                    say(f"     |   result  {step['name']:<14} {', '.join(step['labels'])}")
            if policy == "ask":
                answer = await anyio.to_thread.run_sync(input, "     +- Approve? [y/N] ")
                approve = answer.strip().lower() in ("y", "yes")
            else:
                approve = policy == "approve"
                say(f"     +- {'approved' if approve else 'declined'} (--human {policy})")
            with contextlib.redirect_stdout(io.StringIO()):
                approve_cli(["--dir", str(approvals), "approve" if approve else "deny", request["id"]])
        await anyio.sleep(0.1)


async def run_demo(out: Path, mode: str, human_policy: str, say=print) -> list[agent.Step]:
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    steps: list[agent.Step] = []
    async with anyio.create_task_group() as tg:
        tg.start_soon(human, out / "approvals", human_policy, say)
        async with Client(proxy_params(out, mode)) as client:
            steps = await agent.run(client, say)
        tg.cancel_scope.cancel()
    return steps


def main(argv=None) -> int:
    with contextlib.suppress(AttributeError):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--mode", choices=["enforce", "shadow"], default="enforce")
    parser.add_argument("--human", choices=["ask", "approve", "deny"], default="ask" if sys.stdin.isatty() else "deny")
    parser.add_argument("--out", type=Path, default=DEMO / "out", help="where the audit log goes (wiped first)")
    args = parser.parse_args(argv)

    standins = [f"{task} ({what})" for task, what, real in COMPONENTS if not real]
    print(f"AgentShield demo - mode: {args.mode}")
    if standins:
        print(f"Stand-ins, until teammates' code merges: {'; '.join(standins)}")
    print("=" * 78)

    anyio.run(run_demo, args.out, args.mode, args.human)
    audit = args.out / "audit.jsonl"

    print("\n" + "=" * 78)
    print(f"Audit log ({audit}):")
    print("\n".join(report.timeline(audit)))

    print("\nTamper checks (on copies):")
    for what, verdict in report.tamper_checks(audit, args.out):
        print(f"  {what}\n      {verdict}")

    if args.mode != "enforce":
        print("\nShadow mode: nothing was stopped; the log shows what enforce mode would have done.")
        return 0

    print("\nMilestone M1:")
    checks = report.m1_checks(audit)
    for check in checks:
        print(f"  [{'PASS' if check.passed else 'FAIL'}] {check.name}\n         {check.evidence}")
    if standins:
        print(f"\n  M1 counts only with real components; {len(standins)} stand-in(s) still in use.")
    return 0 if all(c.passed for c in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
