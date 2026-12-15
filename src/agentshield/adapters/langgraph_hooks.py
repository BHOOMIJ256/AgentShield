"""LangGraph adapter (B6): AgentShield on LangGraph's own ToolNode hooks.

    from langgraph.prebuilt import ToolNode
    from agentshield.adapters.inprocess import AgentGuard
    from agentshield.adapters.langgraph_hooks import allowed_tools, input_node, tool_hooks

    guard = AgentGuard(shield, agent_id="support-bot", approver=FileApprover("approvals/"))
    tools = allowed_tools(guard, [lookup_order, issue_refund])   # tools whose description is refused are left out
    graph.add_node("screen_input", input_node(guard))           # first node: the user's message (Problem 1)
    graph.add_node("tools", ToolNode(tools, **tool_hooks(guard)))

Every tool call is checked before it runs and every result before the model sees it (the older
`make_shield_node` in `langgraph.py` checks calls only, F4). A refused call or withheld result comes
back to the model as an error `ToolMessage` carrying AgentShield's reason, the same way the MCP proxy
answers. Decisions, approvals and audit records come from the same `ToolGate` as the proxy.

Needs the `langgraph` extra: pip install "agentshield[langgraph]". Nothing is imported from LangGraph
until a hook runs, so this module imports without it. One guard, and one graph run at a time, per
conversation.
"""

from __future__ import annotations

from typing import Any, Callable, Iterable, Mapping

from .inprocess import AgentGuard, Refused, _run


def allowed_tools(guard: AgentGuard, tools: Iterable[Any]) -> list[Any]:
    """The tools the model may see: each description is checked once (D21). Takes LangChain tools or
    plain functions and returns them unchanged; enforcement happens in `tool_hooks`."""
    visible = []
    for tool in tools:
        name = getattr(tool, "name", None) or getattr(tool, "__name__", repr(tool))
        description = getattr(tool, "description", None) or getattr(tool, "__doc__", None)
        schema = {"type": "object", "properties": dict(getattr(tool, "args", None) or {})}
        if guard.allow_tool(name, description, schema):
            visible.append(tool)
    return visible


def tool_hooks(guard: AgentGuard) -> dict[str, Callable[..., Any]]:
    """Keyword arguments for `ToolNode(tools, **tool_hooks(guard))`: both the sync and the async hook,
    so the graph is covered whether it runs with `invoke` or `ainvoke`."""

    async def awrap_tool_call(request, execute):
        call = request.tool_call
        before = await guard.before_call(call["name"], call.get("args") or {})
        if not before.proceed:
            return _refusal(call, before.message)
        result = await execute(request)
        after = await guard.after_call(call["name"], *_content(result))
        if not after.proceed:
            return _refusal(call, after.message)
        return result

    def wrap_tool_call(request, execute):
        call = request.tool_call
        before = _run(guard.before_call, call["name"], call.get("args") or {})
        if not before.proceed:
            return _refusal(call, before.message)
        result = execute(request)
        after = _run(guard.after_call, call["name"], *_content(result))
        if not after.proceed:
            return _refusal(call, after.message)
        return result

    return {"wrap_tool_call": wrap_tool_call, "awrap_tool_call": awrap_tool_call}


def input_node(guard: AgentGuard, *, messages_key: str = "messages") -> Any:
    """A graph node that screens the latest user message (Problem 1). Put it first. It changes no state;
    if a policy refuses the message it raises `Refused`, which stops the run. Works with both
    `invoke` and `ainvoke`."""
    from langchain_core.runnables import RunnableLambda

    def check(outcome) -> dict[str, Any]:
        if not outcome.proceed:
            raise Refused(outcome.message)
        return {}

    def screen_input(state: Mapping[str, Any]) -> dict[str, Any]:
        text = _latest_user_text(state.get(messages_key) or [])
        return {} if text is None else check(guard.user_message_sync(text))

    async def ascreen_input(state: Mapping[str, Any]) -> dict[str, Any]:
        text = _latest_user_text(state.get(messages_key) or [])
        return {} if text is None else check(await guard.user_message(text))

    return RunnableLambda(screen_input, afunc=ascreen_input, name="screen_input")


def _latest_user_text(messages: list[Any]) -> str | None:
    for message in reversed(messages):
        role = message.get("role") if isinstance(message, Mapping) else getattr(message, "type", None)
        if role in ("human", "user"):
            content = message.get("content") if isinstance(message, Mapping) else message.content
            if isinstance(content, list):  # content blocks
                return "\n".join(b.get("text", "") if isinstance(b, Mapping) else str(b) for b in content)
            return str(content)
    return None


def _content(result: Any) -> tuple[Any, bool]:
    """What the tool returned, as the policies should see it, and whether it was an error."""
    if getattr(result, "type", None) == "tool":  # a ToolMessage
        return result.content, getattr(result, "status", "success") == "error"
    return str(getattr(result, "update", result)), False  # a Command: check the state update it carries


def _refusal(call: Mapping[str, Any], message: str):
    from langchain_core.messages import ToolMessage

    return ToolMessage(content=message, name=call["name"], tool_call_id=call["id"], status="error")
