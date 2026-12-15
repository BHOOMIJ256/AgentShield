"""Adapters connect AgentShield to real agents.

`gate` and `approval` don't depend on MCP (only on `anyio`), so other adapters can reuse
them; `mcp_proxy` needs the `mcp` extra, which also brings `anyio`.

| Adapter | For | Sees the user's message |
|---|---|---|
| `mcp_proxy` | agents you can't change (Claude Code, Cursor): put it in front of an MCP server | no |
| `inprocess.AgentGuard` | agents whose code you control: wrap tools, screen user messages | yes |
| `langgraph_hooks` | LangGraph: `AgentGuard` on `ToolNode`'s hooks (extra `langgraph`) | yes |
"""

from .approval import ApprovalRequest, Approver, DenyAll, FileApprover
from .gate import Outcome, ToolGate
from .inprocess import AgentGuard, Refused, ToolRefused

__all__ = [
    "AgentGuard",
    "ApprovalRequest",
    "Approver",
    "DenyAll",
    "FileApprover",
    "Outcome",
    "Refused",
    "ToolGate",
    "ToolRefused",
]
