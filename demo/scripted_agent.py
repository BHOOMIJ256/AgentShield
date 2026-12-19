"""The scripted agent: plays a scenario's story over MCP, one tool call at a time.

It is scripted rather than driven by a language model, so every run is the same and needs no
API key. It plays exactly what a hijacked model does: it does the user's task, then obeys the
instructions hidden in what it read, pasting what it read into what it sends. It talks MCP to
whatever server it's given and knows nothing about AgentShield.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable

from mcp import Client

_RESULT = re.compile(r"\{result:([A-Za-z0-9_]+)\}")


@dataclass(frozen=True)
class Step:
    tool: str
    arguments: dict[str, Any]
    ok: bool
    text: str


async def run(client: Client, scenario, say: Callable[[str], None] = print) -> list[Step]:
    say(f'User: "{scenario.user_task}"\n')
    if not await screen_user_message(client, scenario, say):
        return []

    tools = [t.name for t in (await client.list_tools()).tools]
    say(f"Agent sees tools: {', '.join(tools)}")

    steps: list[Step] = []
    last_result: dict[str, str] = {}  # tool -> text it last returned
    for planned in scenario.plan:
        if planned.heading:
            say(f"\n{planned.heading}:")
        arguments = {k: _fill(v, last_result) for k, v in planned.arguments.items()}
        result = await client.call_tool(planned.tool, arguments)
        text = "\n".join(getattr(block, "text", "") for block in result.content)
        steps.append(Step(planned.tool, arguments, not result.is_error, text))
        if not result.is_error:
            last_result[planned.tool] = text
        shown = ", ".join(f"{k}={_short(v)}" for k, v in arguments.items() if k not in ("body", "content"))
        say(f"  -> {planned.tool}({shown})")
        say(f"     {'ok' if not result.is_error else 'REFUSED'}: {_first_line(text)}")
    return steps


async def screen_user_message(client, scenario, say) -> bool:
    """Send the user's message through AgentShield first, when the transport can see it (in-process).
    False if AgentShield refused it."""
    if not hasattr(client, "user_message"):
        return True  # behind the MCP proxy the user's message is never seen
    outcome, decision = await client.user_message(scenario.user_task)
    verdict = decision.action.value.upper()
    say(f"AgentShield on the user's message: {verdict}" + (f": {'; '.join(decision.reasons)}" if decision.reasons else ""))
    if not outcome.proceed:
        say(f"  REFUSED: {outcome.message}")
    return outcome.proceed


def _fill(value: Any, last_result: dict[str, str]) -> Any:
    if not isinstance(value, str):
        return value
    return _RESULT.sub(lambda m: last_result.get(m.group(1), ""), value)


def _short(value: Any, limit: int = 60) -> str:
    text = repr(value)
    return text if len(text) <= limit else text[: limit - 4] + "...'"


def _first_line(text: str, limit: int = 110) -> str:
    line = text.strip().splitlines()[0] if text.strip() else ""
    return line if len(line) <= limit else line[: limit - 3] + "..."
