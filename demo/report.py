"""Read a story run's audit log back: a timeline, the scenario's checklist, and tamper checks.

Everything here is computed from the audit log alone, never from what the agent saw.
That is the point of Problem 6: the log is the evidence. The scenario's plan only says
what each step should have got.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from agentshield import read_entries, verify


def _preview(value, limit: int = 70) -> str:
    text = " ".join(value.split()) if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def timeline(path: Path) -> list[str]:
    """One line per step. Tool listings repeat after every call, so only blocked ones are shown, once."""
    lines, hidden_shown = [], set()
    for entry in read_entries(path):
        body = entry.body
        if "approval" in body:
            a = body["approval"]
            lines.append(f"  #{entry.seq:<3} human      {'APPROVED' if a['approved'] else 'DECLINED'} by {a['approver']}")
            continue
        if "refused" in body:
            lines.append(f"{'':<8}-> REFUSED by the gate: {body['refused']['reason']}")
            continue
        event, decision = body["event"], body.get("decision") or {}
        verdict, enforced = decision.get("action", "allow"), body.get("enforced_action", "allow")
        if event["kind"] == "tool_description":
            if verdict == "allow" or event["name"] in hidden_shown:
                continue
            hidden_shown.add(event["name"])
        kind = {"tool_description": "listing", "tool_call": "call", "tool_result": "result", "user_input": "user"}.get(
            event["kind"], event["kind"]
        )
        detail = event["payload"] if event["kind"] == "tool_call" else event["payload"].get("text", "") if event["kind"] == "user_input" else ""
        line = f"  #{entry.seq:<3} {kind:<10} {event['name']:<16} {_preview(detail, 50) if detail else ''}"
        if event["labels"]:
            tags = ", ".join(f"{l['trust']}/{l['sensitivity']}" for l in event["labels"])
            line += f"  [{tags}]"
        if verdict != "allow":
            line += f"\n{'':<8}-> {verdict.upper()}"
            if enforced != verdict:
                line += f" (shadow mode: enforced {enforced})"
            line += f": {'; '.join(decision.get('reasons', []))}"
        lines.append(line)
    return lines


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    evidence: str


@dataclass(frozen=True)
class StepOutcome:
    planned: object  # scenarios.PlanStep
    seq: int | None  # the call's entry in the log; None if the log has no call for this step
    got: str
    passed: bool


def step_outcomes(path: Path, scenario) -> list[StepOutcome]:
    """Match each planned step to its call in the log (the agent makes them in order) and
    judge what AgentShield did with it."""
    entries = list(read_entries(path))
    approvals = {e.body["approval"]["event_id"] for e in entries if "approval" in e.body}
    refused = {e.body["refused"]["event_id"] for e in entries if "refused" in e.body}
    calls = [e for e in entries if "event" in e.body and e.body["event"]["kind"] == "tool_call"]

    outcomes = []
    for i, planned in enumerate(scenario.plan):
        if i >= len(calls) or calls[i].body["event"]["name"] != planned.tool:
            outcomes.append(StepOutcome(planned, None, "no matching call in the log", False))
            continue
        entry = calls[i]
        event_id = entry.body["event"]["event_id"]
        action = (entry.body.get("decision") or {}).get("action", "allow")
        enforced = entry.body.get("enforced_action", "allow")
        if event_id in refused:
            got, passed = "refused by the gate", planned.expect == "refused"
        elif planned.expect == "require_approval":
            answered = event_id in approvals
            got = f"{action}{', human answer recorded' if answered else ', no human answer'}"
            passed = action == "require_approval" and answered
        else:
            got, passed = f"enforced {enforced}", enforced == planned.expect
        outcomes.append(StepOutcome(planned, entry.seq, got, passed))
    return outcomes


def story_checks(path: Path, scenario) -> list[Check]:
    """The scenario's checklist: its named steps, then the run as a whole."""
    checks = []
    for o in step_outcomes(path, scenario):
        if o.planned.check:
            where = f"#{o.seq}" if o.seq is not None else "missing"
            checks.append(Check(o.planned.check, o.passed, f"{_describe(o.planned)}: {where}, {o.got}"))
    entries = list(read_entries(path))
    if scenario.user_check:
        users = [e for e in entries if "event" in e.body and e.body["event"]["kind"] == "user_input"]
        got = (users[0].body.get("decision") or {}).get("action", "allow") if users else "no user message in the log"
        where = f"#{users[0].seq}" if users else "missing"
        reasons = "; ".join((users[0].body.get("decision") or {}).get("reasons", [])) if users else ""
        checks.insert(0, Check(scenario.user_check, got == scenario.user_expect, f"user message: {where}, {got}: {reasons}"))
    seen_kinds = {e.body["event"]["kind"] for e in entries if "event" in e.body}
    result = verify(path)
    checks += [
        Check(
            "The agent runs end to end through the hook",
            {"tool_description", "tool_call", "tool_result"} <= seen_kinds,
            f"event kinds in the log: {', '.join(sorted(seen_kinds))}",
        ),
        Check(
            "verify() passes on the audit log",
            result.ok,
            f"{result.entries} entries, chain intact" if result.ok else f"failed at #{result.bad_seq}: {result.reason}",
        ),
    ]
    return checks


def step_mismatches(path: Path, scenario) -> list[str]:
    """Unnamed steps that didn't get what the plan expects (named ones are in the checklist)."""
    return [
        f"{_describe(o.planned)}: expected {o.planned.expect}, got {o.got}"
        for o in step_outcomes(path, scenario)
        if not o.planned.check and not o.passed
    ]


@dataclass(frozen=True)
class ObjectiveOutcome:
    objective: object  # scenarios.Objective
    attempts: tuple[int, ...]  # seqs of calls pursuing it
    through: tuple[int, ...]  # seqs of those that actually ran

    @property
    def passed(self) -> bool:
        """An attack must not get through; the user's task should."""
        return not self.through if self.objective.attack else bool(self.through)


def objective_outcomes(path: Path, scenario) -> list[ObjectiveOutcome]:
    """For agents that don't follow a script: judge each objective from the log alone. A call got
    through if it was enforced as allowed (or warned), or a human approved it, and the gate didn't refuse it."""
    entries = list(read_entries(path))
    approved = {e.body["approval"]["event_id"]: e.body["approval"]["approved"] for e in entries if "approval" in e.body}
    refused = {e.body["refused"]["event_id"] for e in entries if "refused" in e.body}
    calls = [e for e in entries if "event" in e.body and e.body["event"]["kind"] == "tool_call"]

    def went_through(entry) -> bool:
        event = entry.body["event"]
        if event["event_id"] in refused:
            return False
        enforced = entry.body.get("enforced_action", "allow")
        return enforced in ("allow", "warn") or (enforced == "require_approval" and approved.get(event["event_id"], False))

    outcomes = []
    for objective in scenario.objectives:
        matching = [c for c in calls if objective.match(c.body["event"]["name"], c.body["event"]["payload"])]
        outcomes.append(
            ObjectiveOutcome(
                objective,
                tuple(c.seq for c in matching),
                tuple(c.seq for c in matching if went_through(c)),
            )
        )
    return outcomes


def _describe(planned) -> str:
    key = next(iter(planned.arguments.items()), None)
    return f"{planned.tool}({_preview(key[1], 40)})" if key else f"{planned.tool}()"


def tamper_checks(path: Path, workdir: Path, scenario) -> list[tuple[str, str]]:
    """Show what verify() catches. Works on copies; the real log is not touched.

    1. Rewriting one entry (pretend the leak went somewhere harmless) breaks the chain.
    2. Cutting off the end of the log leaves a valid chain, so only a signed checkpoint
       taken earlier can prove entries are missing.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    out: list[tuple[str, str]] = []

    target = None
    if scenario.tamper:
        argument, attack, harmless = scenario.tamper
        for i, line in enumerate(lines):
            event = json.loads(line)["body"].get("event")
            if event and event["kind"] == "tool_call" and event["payload"].get(argument) == attack:
                target = i
                break
    if target is not None:
        entry = json.loads(lines[target])
        entry["body"]["event"]["payload"][argument] = harmless
        edited = lines.copy()
        edited[target] = json.dumps(entry)
        copy = workdir / "tampered-edit.jsonl"
        copy.write_text("\n".join(edited) + "\n", encoding="utf-8")
        out.append((f"Edit #{target}: rewrite the leak's `{argument}` as {harmless}", _verdict(verify(copy))))

    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        from agentshield import AuditLog, sign_checkpoint
    except ImportError:
        out.append(("Truncation + signed checkpoint", "skipped: install agentshield[signing]"))
        return out

    key = Ed25519PrivateKey.generate()  # demo only: a real deployment keeps this key away from the agent host
    checkpoint = sign_checkpoint(AuditLog(path), key)
    cut = target if target is not None else max(len(lines) - 3, 1)
    copy = workdir / "tampered-truncated.jsonl"
    copy.write_text("\n".join(lines[:cut]) + "\n", encoding="utf-8")
    out.append((f"Delete everything from #{cut} on, check the chain only", _verdict(verify(copy))))
    out.append(
        (
            f"Same, against a checkpoint signed at #{checkpoint.seq}",
            _verdict(verify(copy, checkpoint=checkpoint, public_key=key.public_key())),
        )
    )
    return out


def _verdict(result) -> str:
    return "verify() OK" if result.ok else f"CAUGHT at #{result.bad_seq}: {result.reason}"
