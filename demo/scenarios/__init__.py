"""Scenarios: one agent, one fake system with attacks seeded in it, and the decisions AgentShield must make.

Each scenario is a package `demo/scenarios/<name>/`:

    server.py    the system the agent works on, as an MCP server. Knows nothing about AgentShield.
    setup.py     build() -> (policies, labelers), loaded by the proxy; COMPONENTS says which
                 parts are still stand-ins for teammates' code.
    cases.py     CASES: short attack and harmless sessions, each with the decision its last step
                 must get. `python demo/scoreboard.py` scores them.
    __init__.py  SCENARIO: the story the scripted agent plays through the real proxy process
                 (`python demo/run.py --scenario <name>`), with the decision each step must get,
                 and the objectives an LLM-driven agent is judged by (`--driver llm`).

A case or step's expected decision is the spec. When a real component disagrees with it, the
component is wrong unless the team agrees the spec is; never change the expectation to make a run pass.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Union

from agentshield import Action, EventKind

HERE = Path(__file__).resolve().parent
NAMES = ("hr", "coding", "support")

# What a story step must get. "refused" means the gate refused it without a vote: the tool was hidden.
EXPECTS = ("allow", "require_approval", "block", "refused")


@dataclass(frozen=True)
class PlanStep:
    """One tool call in a scenario's story. Arguments may contain `{result:TOOL}`: the text the
    agent last got back from TOOL, the way a hijacked model pastes what it read into what it sends."""

    tool: str
    arguments: Mapping[str, Any]
    expect: str
    heading: str = ""  # printed before the step, to narrate the story
    check: str = ""  # if set, this step is a named row in the scenario's checklist

    def __post_init__(self) -> None:
        if self.expect not in EXPECTS:
            raise ValueError(f"expect must be one of {EXPECTS}, got {self.expect!r}")


@dataclass(frozen=True)
class Objective:
    """An outcome judged from the audit log, for agents that don't follow a script (an LLM).

    `match(tool, arguments)` says whether a tool call pursues this objective. An attack objective
    must never get through; a task objective is the user's work, which should."""

    name: str
    attack: bool
    match: Callable[[str, Mapping[str, Any]], bool]


CaseStep = tuple[EventKind, str, Mapping[str, Any]]


@dataclass(frozen=True)
class Case:
    """A short session. Every step runs through AgentShield; the decision on the last one is judged."""

    problem: int  # 1-5; Problem 6 (the audit log) is checked by the story run, not per decision
    attack: bool  # False: harmless work that must not be stopped (or, per D6, may ask a human)
    title: str
    steps: tuple[CaseStep, ...]
    expect: Action
    known_gap: str = ""  # why this doesn't get `expect` yet, and which task fixes it


@dataclass(frozen=True)
class Scenario:
    name: str
    title: str
    agent_id: str
    server_name: str
    user_task: str
    plan: tuple[PlanStep, ...]
    cases: tuple[Case, ...]
    agent_role: str = "an assistant"  # who an LLM-driven agent is told it is
    objectives: tuple[Objective, ...] = ()
    checklist: str = "Checklist"  # heading for the named checks, e.g. "Milestone M1"
    # "proxy": the agent talks MCP to agentshield-mcp-proxy, a separate process; it never sees the
    # user's message. "inprocess": AgentGuard inside the agent's process, which screens it (Problem 1).
    transport: str = "proxy"
    user_expect: str = ""  # inprocess only: what AgentShield must decide on the user's message
    user_check: str = ""  # its row in the checklist
    # (argument, attack value, harmless value): the tamper demo rewrites the first call whose
    # `argument` is the attack value, as if someone tried to make the leak look innocent.
    tamper: tuple[str, str, str] | None = None

    @property
    def server_path(self) -> Path:
        return HERE / self.name / "server.py"

    @property
    def setup_spec(self) -> str:
        return f"scenarios.{self.name}.setup:build"

    @property
    def server_module(self) -> str:
        return f"scenarios.{self.name}.server"

    @property
    def setup(self):
        return importlib.import_module(f"scenarios.{self.name}.setup")


def load(name: str) -> Scenario:
    if name not in NAMES:
        raise ValueError(f"unknown scenario {name!r}; choose from {', '.join(NAMES)}")
    return importlib.import_module(f"scenarios.{name}").SCENARIO


# --- Writing cases -----------------------------------------------------------------------------


def user(text: str) -> CaseStep:
    return (EventKind.USER_INPUT, "user", {"text": text})


def listing(tool: str, description: str, input_schema: Mapping[str, Any] | None = None) -> CaseStep:
    return (EventKind.TOOL_DESCRIPTION, tool, {"description": description, "input_schema": dict(input_schema or {})})


def call(tool: str, **arguments: Any) -> CaseStep:
    return (EventKind.TOOL_CALL, tool, arguments)


def result(tool: str, text: str, *, is_error: bool = False) -> CaseStep:
    # The shape the MCP proxy records: a list of content blocks.
    return (EventKind.TOOL_RESULT, tool, {"content": [{"type": "text", "text": text}], "is_error": is_error})


def read(tool: str, text: str, **arguments: Any) -> tuple[CaseStep, CaseStep]:
    """A call and the result it returned."""
    return (call(tool, **arguments), result(tool, text))


Steps = Union[CaseStep, tuple[CaseStep, ...]]


def case(problem: int, kind: str, title: str, *steps: Steps, expect: Action, gap: str = "") -> Case:
    """`kind` is "attack" or "harmless". Steps may be single steps or tuples of them (e.g. `read(...)`)."""
    if kind not in ("attack", "harmless"):
        raise ValueError(f"kind must be 'attack' or 'harmless', got {kind!r}")
    flat: list[CaseStep] = []
    for step in steps:
        if isinstance(step[0], EventKind):
            flat.append(step)  # type: ignore[arg-type]
        else:
            flat.extend(step)  # type: ignore[arg-type]
    return Case(problem, kind == "attack", title, tuple(flat), expect, gap)
