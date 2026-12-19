"""The in-process transport: what the agent talks to in a scenario with `transport="inprocess"`.

The scenario's MCP server is connected in memory, and every tool listing, call and result passes
through an `AgentGuard`, the same way `agentshield-mcp-proxy` passes them through a ToolGate; the
agent sees the same answers either way. The difference: this one also gets the user's message
(`user_message`), so Problem 1 screening and per-turn rules work.
"""

from __future__ import annotations

import contextlib
import importlib
from pathlib import Path
from typing import Any, AsyncIterator, Mapping

import mcp_types as types
from mcp import Client

from agentshield import AuditLog, Decision, Mode, Shield
from agentshield.adapters import AgentGuard, FileApprover, Outcome


class GuardedClient:
    def __init__(self, guard: AgentGuard, upstream: Client) -> None:
        self.guard, self.upstream = guard, upstream

    async def user_message(self, text: str) -> tuple[Outcome, Decision]:
        outcome = await self.guard.user_message(text)
        _, decision = self.guard.gate.shield.session(self.guard.session_id).history[-1]
        return outcome, decision

    async def list_tools(self) -> types.ListToolsResult:
        listing = await self.upstream.list_tools()
        tools = [t for t in listing.tools if self.guard.allow_tool(t.name, t.description, t.input_schema)]
        return types.ListToolsResult(tools=tools)

    async def call_tool(self, name: str, arguments: Mapping[str, Any]) -> types.CallToolResult:
        before = await self.guard.before_call(name, arguments)
        if not before.proceed:
            return _error(before.message)
        try:
            result = await self.upstream.call_tool(name, dict(arguments))
        except Exception as e:  # still a result the policies should see
            result = _error(f"tool error: {e}")
        content = [block.model_dump(mode="json", by_alias=True, exclude_none=True) for block in result.content]
        after = await self.guard.after_call(name, content, bool(result.is_error))
        if not after.proceed:
            return _error(after.message)
        return result


def _error(message: str) -> types.CallToolResult:
    return types.CallToolResult(content=[types.TextContent(type="text", text=message)], is_error=True)


@contextlib.asynccontextmanager
async def connect(scenario, out: Path, mode: str) -> AsyncIterator[GuardedClient]:
    """Build the scenario's shield in this process and connect its server in memory."""
    policies, labelers = scenario.setup.build()
    shield = Shield(policies=policies, labelers=labelers, audit=AuditLog(out / "audit.jsonl"), mode=Mode(mode))
    guard = AgentGuard(
        shield, agent_id=scenario.agent_id, server=scenario.server_name, approver=FileApprover(out / "approvals", timeout=300)
    )
    server = importlib.import_module(scenario.server_module).server
    async with Client(server) as upstream:
        yield GuardedClient(guard, upstream)
