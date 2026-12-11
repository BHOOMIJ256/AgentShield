"""Human-in-the-loop approval handlers for Action.REQUIRE_APPROVAL decisions."""

from __future__ import annotations

import json
from typing import Protocol

from agentshield.model import Decision, Event


class ApprovalHandler(Protocol):
    """Decides whether a REQUIRE_APPROVAL tool call is allowed to proceed."""

    def request_approval(self, event: Event, decision: Decision) -> bool: ...


class AutoDenyApprovalHandler:
    """Always denies REQUIRE_APPROVAL actions (safe default for unattended/CI runs)."""

    def request_approval(self, event: Event, decision: Decision) -> bool:
        return False


class AutoApproveApprovalHandler:
    """Always approves REQUIRE_APPROVAL actions (for explicit testing only)."""

    def request_approval(self, event: Event, decision: Decision) -> bool:
        return True


class CLIApprovalHandler:
    """Interactive terminal prompt asking a human operator to approve or deny a flagged tool call."""

    def request_approval(self, event: Event, decision: Decision) -> bool:
        print("\n" + "=" * 72)
        print("AGENTSHIELD APPROVAL REQUIRED")
        print("=" * 72)
        print(f"Tool:       {event.name}")
        print(f"Session:    {event.session_id}")
        print(f"Policy:     {decision.policy_id or 'unknown'}")
        print(f"Arguments:  {json.dumps(dict(event.payload), indent=2, default=str)}")
        if decision.reasons:
            print("Reasons:")
            for reason in decision.reasons:
                print(f"  - {reason}")
        print("=" * 72)
        try:
            answer = input("Approve this action? [y/N]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return False
        return answer in ("y", "yes")
