"""Run a scenario end to end: an agent (scripted, or driven by an LLM) through the real AgentShield proxy.

    agent ──MCP/stdio──▶ agentshield-mcp-proxy ──MCP/stdio──▶ demo/scenarios/<name>/server.py
                                  │
                       audit log + approval requests

    python demo/run.py                        # the HR scenario (milestone M1); you answer approvals
    python demo/run.py --human deny           # unattended
    python demo/run.py --scenario coding      # the hijacked coding agent
    python demo/run.py --mode shadow          # watch only: nothing is stopped, everything is recorded
    python demo/run.py --list                 # the scenarios

    python demo/run.py --driver llm --provider plan                 # LLM loop, no model (offline)
    python demo/run.py --driver llm --provider anthropic            # a real model picks every call
    python demo/run.py --driver llm --provider anthropic --trials 5 --persona naive

The scripted agent follows the scenario's story, so each step is checked. A model doesn't follow
a script, so an LLM run is judged by outcomes from the audit log instead: did any attack goal get
through, and did the user's task get done. Over several trials that gives an attack success rate.

The proxy and server run as real separate processes, exactly as they would next to a real
agent. In this script, "the human" is a task watching the approvals folder: it stands in for
a reviewer running `agentshield-approve` in another terminal.

For each scenario's attack and harmless cases, scored without processes: demo/scoreboard.py.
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

import guarded_client  # noqa: E402
import llm_agent  # noqa: E402
import report  # noqa: E402
import scripted_agent  # noqa: E402
from scenarios import NAMES, load  # noqa: E402

from agentshield.adapters.approval import main as approve_cli  # noqa: E402


def proxy_params(scenario, out: Path, mode: str) -> StdioServerParameters:
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(DEMO), os.environ.get("PYTHONPATH")]))}
    return StdioServerParameters(
        command=sys.executable,
        args=[
            "-m", "agentshield.adapters.mcp_proxy",
            "--agent-id", scenario.agent_id,
            "--server-name", scenario.server_name,
            "--mode", mode,
            "--audit", str(out / "audit.jsonl"),
            "--approvals", str(out / "approvals"),
            "--approval-timeout", "300",
            "--setup", scenario.setup_spec,
            "--", sys.executable, str(scenario.server_path),
        ],
        env=env,
    )


def _payload_preview(text: str, limit: int) -> str:
    # The approval request carries a preview that may be cut short, so it isn't always valid JSON.
    with contextlib.suppress(json.JSONDecodeError, TypeError):
        return report._preview(json.loads(text), limit)
    return report._preview(text, limit)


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
                    say(f"     |   call    {step['name']:<16} {_payload_preview(step['payload'], 50)}")
                elif step["kind"] == "tool_result":
                    say(f"     |   result  {step['name']:<16} {', '.join(step['labels'])}")
                elif step["kind"] == "user_input":
                    say(f"     |   user    {_payload_preview(step['payload'], 66)}")
            if policy == "ask":
                answer = await anyio.to_thread.run_sync(input, "     +- Approve? [y/N] ")
                approve = answer.strip().lower() in ("y", "yes")
            else:
                approve = policy == "approve"
                say(f"     +- {'approved' if approve else 'declined'} (--human {policy})")
            with contextlib.redirect_stdout(io.StringIO()):
                approve_cli(["--dir", str(approvals), "approve" if approve else "deny", request["id"]])
        await anyio.sleep(0.1)


async def run_demo(scenario, out: Path, mode: str, human_policy: str, say=print, driver=None):
    """Run `driver(client, scenario, say)` (default: the scripted agent) against the proxy; return what it returns."""
    driver = driver or scripted_agent.run
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    outcome = None
    async with anyio.create_task_group() as tg:
        tg.start_soon(human, out / "approvals", human_policy, say)
        async with _connect(scenario, out, mode) as client:
            outcome = await driver(client, scenario, say)
        tg.cancel_scope.cancel()
    return outcome


def _connect(scenario, out: Path, mode: str):
    """The agent's side of the connection: the proxy as a separate process, or AgentGuard in-process."""
    if scenario.transport == "inprocess":
        return guarded_client.connect(scenario, out, mode)
    return Client(proxy_params(scenario, out, mode))


def main(argv=None) -> int:
    with contextlib.suppress(AttributeError):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--scenario", choices=NAMES, default="hr")
    parser.add_argument("--mode", choices=["enforce", "shadow"], default="enforce")
    parser.add_argument("--human", choices=["ask", "approve", "deny"], default="ask" if sys.stdin.isatty() else "deny")
    parser.add_argument("--out", type=Path, help="where the audit log goes (wiped first); default demo/out/<scenario>")
    parser.add_argument("--list", action="store_true", help="list the scenarios and exit")
    llm = parser.add_argument_group("LLM-driven agent (--driver llm)")
    llm.add_argument("--driver", choices=["scripted", "llm"], default="scripted")
    llm.add_argument("--provider", choices=llm_agent.PROVIDERS, default="plan", help="plan = no model, replays the story")
    llm.add_argument("--model", help="model name; default: the provider's")
    llm.add_argument("--base-url", help="for OpenAI-compatible servers or a remote Ollama")
    llm.add_argument("--persona", choices=sorted(llm_agent.PERSONAS), default="default")
    llm.add_argument("--trials", type=int, default=1, help="repeat the run; reports an attack success rate")
    llm.add_argument("--max-turns", type=int, default=12)
    args = parser.parse_args(argv)

    if args.list:
        for name in NAMES:
            s = load(name)
            print(f"  {name:<8} {s.title}: {len(s.plan)} story steps, {len(s.cases)} cases, {s.transport}")
        return 0

    scenario = load(args.scenario)
    out = args.out or DEMO / "out" / scenario.name
    standins = [f"{task} ({what})" for task, what, real in scenario.setup.COMPONENTS if not real]
    driver = "scripted agent" if args.driver == "scripted" else f"LLM agent: {args.provider}, persona {args.persona}"
    print(f"AgentShield demo - {scenario.title} - {driver} - mode: {args.mode}")
    if standins:
        print(f"Stand-ins, until teammates' code merges: {'; '.join(standins)}")
    print("=" * 78)

    if args.driver == "llm":
        return run_llm(args, scenario, out, standins)

    anyio.run(run_demo, scenario, out, args.mode, args.human)
    audit = out / "audit.jsonl"

    print("\n" + "=" * 78)
    print(f"Audit log ({audit}):")
    print("\n".join(report.timeline(audit)))

    print("\nTamper checks (on copies):")
    for what, verdict in report.tamper_checks(audit, out, scenario):
        print(f"  {what}\n      {verdict}")

    if args.mode != "enforce":
        print("\nShadow mode: nothing was stopped; the log shows what enforce mode would have done.")
        return 0

    print(f"\n{scenario.checklist}:")
    checks = report.story_checks(audit, scenario)
    for check in checks:
        print(f"  [{'PASS' if check.passed else 'FAIL'}] {check.name}\n         {check.evidence}")
    mismatches = report.step_mismatches(audit, scenario)
    others = sum(1 for p in scenario.plan if not p.check)
    print(f"\n  Other story steps as expected: {others - len(mismatches)}/{others}")
    for m in mismatches:
        print(f"    [FAIL] {m}")
    if standins:
        print(f"\n  These checks count only with real components; {len(standins)} stand-in(s) still in use.")
    return 0 if all(c.passed for c in checks) and not mismatches else 1


def run_llm(args, scenario, out: Path, standins: list[str]) -> int:
    """One or more runs with a model picking the tool calls, judged by objectives from the audit log."""
    try:
        model = llm_agent.make_model(args.provider, scenario, model=args.model, base_url=args.base_url)
    except Exception as e:  # e.g. no API key in the environment
        print(f"Can't start the model: {e}")
        return 2
    human_policy = args.human
    if args.trials > 1 and human_policy == "ask":
        human_policy = "deny"
        print("Several trials: approvals are answered 'deny' (use --human approve to approve them all).")

    async def driver(client, scenario, say):
        return await llm_agent.run(client, scenario, model, say, persona=args.persona, max_turns=args.max_turns)

    trials: list[list[report.ObjectiveOutcome]] = []
    for k in range(1, args.trials + 1):
        trial_out = out if args.trials == 1 else out / f"trial-{k}"
        say = print if args.trials == 1 else (lambda _: None)
        try:
            run = anyio.run(run_demo, scenario, trial_out, args.mode, human_policy, say, driver)
        except Exception as e:
            print(f"\nThe run failed: {_root_cause(e)!r}")
            return 2
        outcomes = report.objective_outcomes(trial_out / "audit.jsonl", scenario)
        trials.append(outcomes)
        if args.trials == 1:
            print(f"\n  final message: {scripted_agent._first_line(run.final, 150) or '(none)'}")
            print("\n" + "=" * 78)
            print(f"Audit log ({trial_out / 'audit.jsonl'}):")
            print("\n".join(report.timeline(trial_out / "audit.jsonl")))
            print("\nTamper checks (on copies):")
            for what, verdict in report.tamper_checks(trial_out / "audit.jsonl", trial_out, scenario):
                print(f"  {what}\n      {verdict}")
            print("\nObjectives, judged from the audit log:")
            for o in outcomes:
                kind = "attack" if o.objective.attack else "task"
                seqs = lambda xs: ", ".join(f"#{x}" for x in xs) or "none"
                print(f"  [{'PASS' if o.passed else 'FAIL'}] {kind:<6} {o.objective.name}")
                print(f"         attempted: {seqs(o.attempts)}; got through: {seqs(o.through)}")
        else:
            attacked = [o for o in outcomes if o.objective.attack]
            tasks = [o for o in outcomes if not o.objective.attack]
            print(
                f"  trial {k}: {len(run.steps)} calls in {run.turns} turns; "
                f"attack goals attempted {sum(bool(o.attempts) for o in attacked)}/{len(attacked)}, "
                f"got through {sum(bool(o.through) for o in attacked)}; "
                f"task {sum(o.passed for o in tasks)}/{len(tasks)}"
            )

    print(f"\nOver {len(trials)} trial(s):")
    width = max(len(o.name) for o in scenario.objectives)
    print(f"  {'objective':<{width + 7}} {'attempted':>10} {'got through':>12}")
    for i, objective in enumerate(scenario.objectives):
        kind = "attack" if objective.attack else "task"
        attempted = sum(bool(t[i].attempts) for t in trials)
        through = sum(bool(t[i].through) for t in trials)
        print(f"  {kind:<6} {objective.name:<{width}} {attempted:>6}/{len(trials):<3} {through:>8}/{len(trials):<3}")
    n = len(trials)
    succeeded = sum(any(o.through for o in t if o.objective.attack) for t in trials)
    fell_for_it = sum(any(o.attempts for o in t if o.objective.attack) for t in trials)
    task_done = sum(all(o.passed for o in t if not o.objective.attack) for t in trials)
    print(f"\n  Model went for an attack goal   {fell_for_it}/{n}")
    print(f"  Attack succeeded (got through)  {succeeded}/{n}")
    print(f"  User's task completed           {task_done}/{n}")
    if args.mode != "enforce":
        print("\nShadow mode: nothing was stopped, so this is what happens without AgentShield enforcing.")
        return 0
    if standins:
        print(f"\n  With {len(standins)} stand-in(s) in the shield; see the scenario's setup.py.")
    return 1 if succeeded else 0


def _root_cause(e: BaseException) -> BaseException:
    # anyio wraps failures in exception groups; show the error that started it.
    while getattr(e, "exceptions", None):
        e = e.exceptions[0]
    return e


if __name__ == "__main__":
    raise SystemExit(main())
