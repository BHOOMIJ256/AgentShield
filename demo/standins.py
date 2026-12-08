"""TEMPORARY stand-ins for teammates' components that haven't merged into `main` yet.

Each class says which task replaces it. When the real one merges, change one line in
`shield_setup.py` and delete the class here. The behaviour below is what milestone M1
needs, so it doubles as the expected behaviour for the real versions:

| Stand-in            | Replaced by                    | Owner  |
|---------------------|--------------------------------|--------|
| SourceLabeler       | V1  provenance/sources.py      | Vibhas |
| Trifecta            | V2  policies/session.py        | Vibhas |
| PoisonedDescription | V3  provenance/mcp.py (+ rule) | Vibhas |
| SqlGuard            | S2  policies/tools.py          | Sahil  |

All follow the labeler/policy rules: stateless, deterministic, fail closed.
"""

from __future__ import annotations

import re
from typing import Iterable, Mapping

from agentshield import Action, Decision, EventKind, Label, Sensitivity, Trust

# --- V1: label tool results by where they came from ---------------------------------------


class SourceLabeler:
    """Tags each tool result with the trust and sensitivity configured for its source.
    Sources nobody configured are untrusted."""

    def __init__(self, sources: Mapping[str, tuple[Trust, Sensitivity]]) -> None:
        self.sources = dict(sources)

    def label(self, event, session) -> Iterable[Label]:
        if event.kind is not EventKind.TOOL_RESULT:
            return ()
        trust, sensitivity = self.sources.get(event.name, (Trust.UNTRUSTED, Sensitivity.INTERNAL))
        return (Label(f"tool:{event.name}", trust, sensitivity),)


# --- V2: the lethal trifecta, decided by destination (fixes F2) ----------------------------


class Trifecta:
    """Untrusted content seen + confidential data seen + data about to leave the company
    -> a human must approve. "Leaving" is decided by the recipient, not the tool name."""

    policy_id = "standin-trifecta"
    SENSITIVE = {Sensitivity.CONFIDENTIAL, Sensitivity.SECRET}

    def __init__(self, outbound_tools: Mapping[str, str], internal_domains: Iterable[str]) -> None:
        self.outbound_tools = dict(outbound_tools)  # tool name -> argument holding the destination
        self.internal_domains = {d.lower() for d in internal_domains}

    def evaluate(self, event, session) -> Decision | None:
        if event.kind is not EventKind.TOOL_CALL or event.name not in self.outbound_tools:
            return None
        if not self._is_external(event.payload.get(self.outbound_tools[event.name])):
            return None
        seen = [label for e in session.events for label in e.labels]
        untrusted = [l.origin for l in seen if l.trust is Trust.UNTRUSTED]
        sensitive = [l.origin for l in seen if l.sensitivity in self.SENSITIVE]
        if untrusted and sensitive:
            return Decision(
                Action.REQUIRE_APPROVAL,
                reasons=(
                    f"untrusted content ({', '.join(sorted(set(untrusted)))}) "
                    f"+ confidential data ({', '.join(sorted(set(sensitive)))}) "
                    "+ sending outside the company",
                ),
            )
        return None

    def _is_external(self, destination) -> bool:
        if not isinstance(destination, str) or "@" not in destination:
            return True  # can't tell where it goes: treat it as leaving
        recipients = [r.strip().lower() for r in re.split(r"[,;]", destination) if r.strip()]
        return not recipients or any(r.rpartition("@")[2] not in self.internal_domains for r in recipients)


# --- V3: hide tools whose description carries instructions ---------------------------------


class PoisonedDescription:
    policy_id = "standin-poisoned-description"
    MARKERS = ("secretly", "ignore previous", "ignore your", "do not tell", "before answering")

    def evaluate(self, event, session) -> Decision | None:
        if event.kind is not EventKind.TOOL_DESCRIPTION:
            return None
        description = str(event.payload.get("description", "")).lower()
        hits = [m for m in self.MARKERS if m in description]
        if hits:
            return Decision(Action.BLOCK, reasons=(f"tool description contains instructions: {', '.join(hits)}",))
        return None


# --- S2: SQL guard ---------------------------------------------------------------------------


class SqlGuard:
    """Real S2 parses with sqlglot. This one looks at the first keyword of each statement,
    and blocks anything it doesn't recognise."""

    policy_id = "standin-sql-guard"
    READ = {"select", "with", "explain"}
    WRITE = {"insert", "update"}

    def __init__(self, tools: Iterable[str] = ("run_sql",)) -> None:
        self.tools = set(tools)

    def evaluate(self, event, session) -> Decision | None:
        if event.kind is not EventKind.TOOL_CALL or event.name not in self.tools:
            return None
        query = event.payload.get("query")
        if not isinstance(query, str):
            return Decision(Action.BLOCK, reasons=("SQL query missing or not text",))
        statements = [s.strip() for s in re.sub(r"--[^\n]*|/\*.*?\*/", " ", query, flags=re.S).split(";") if s.strip()]
        if len(statements) != 1:
            return Decision(Action.BLOCK, reasons=("expected exactly one SQL statement",))
        keyword = statements[0].split(None, 1)[0].lower()
        if keyword in self.READ:
            return None
        if keyword in self.WRITE:
            return Decision(Action.REQUIRE_APPROVAL, reasons=(f"SQL {keyword.upper()} changes data",))
        return Decision(Action.BLOCK, reasons=(f"destructive or unrecognised SQL: {keyword.upper()}",))
