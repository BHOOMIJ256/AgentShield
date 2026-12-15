"""In-process adapter: for agents whose code you control (a custom loop, LangGraph, any framework).

Unlike the MCP proxy, it sees the user's message, so Problem 1 screening and per-turn rules work.
It's built on the same `ToolGate` as the proxy, so decisions, approvals, hidden tools and audit
records are identical whichever adapter is used.

    guard = AgentGuard(shield, agent_id="support-bot", approver=FileApprover("approvals/"))

    await guard.user_message(text)              # before the agent acts on what the user typed
    tools = guard.tools([lookup_order, refund])   # wrapped; tools whose description is refused are left out
    result = await tools[0](order_id="A17")       # runs only if AgentShield allows it; else ToolRefused

Wrapped tools keep their name, docstring and signature, so frameworks that build a tool schema
from a function still work. For LangGraph, use `agentshield.adapters.langgraph_hooks` instead
of wrapping: it hooks LangGraph's ToolNode directly.

Async is the native path. Sync wrappers and the `*_sync` methods drive the async gate on a private
event loop, so they can't be called from a thread that is already running one; frameworks that run
sync tools in worker threads (LangGraph does) are fine.
"""

from __future__ import annotations

import asyncio
import contextvars
import functools
import inspect
from typing import Any, Callable, Iterable, Mapping

import anyio

from ..kernel import Shield
from .approval import Approver
from .gate import Outcome, ToolGate


class Refused(Exception):
    """AgentShield refused a user message, a tool call or a tool result. The message says why."""


class ToolRefused(Refused):
    pass


class AgentGuard:
    """One guard per conversation (session)."""

    def __init__(
        self,
        shield: Shield,
        *,
        agent_id: str,
        server: str = "local",
        approver: Approver | None = None,
        session_id: str | None = None,
    ) -> None:
        self.gate = ToolGate(shield, agent_id=agent_id, server=server, approver=approver, session_id=session_id)

    @property
    def session_id(self) -> str:
        return self.gate.session_id

    # --- the user's message ---------------------------------------------------------------

    async def user_message(self, text: str) -> Outcome:
        """Check what the user typed. Returns the outcome; `proceed` is False only if a policy refused it."""
        return await self.gate.user_input(text)

    def user_message_sync(self, text: str) -> Outcome:
        return _run(self.gate.user_input, text)

    # --- tool listings -------------------------------------------------------------------

    def allow_tool(self, name: str, description: str | None, input_schema: Mapping[str, Any] | None = None) -> bool:
        """Check a tool's description before the model sees it. False: leave the tool out (D21)."""
        return self.gate.describe_tool(name, description, input_schema or {})

    # --- tool calls and results ------------------------------------------------------------

    async def before_call(self, name: str, arguments: Mapping[str, Any]) -> Outcome:
        return await self.gate.before_call(name, arguments)

    async def after_call(self, name: str, content: Any, is_error: bool = False) -> Outcome:
        return await self.gate.after_call(name, content, is_error)

    async def call(self, name: str, arguments: Mapping[str, Any], run: Callable[[], Any]) -> Any:
        """Check the call, run it (sync or async), check the result, return it, or raise ToolRefused."""
        before = await self.before_call(name, arguments)
        if not before.proceed:
            raise ToolRefused(before.message)
        try:
            result = run()
            if inspect.isawaitable(result):
                result = await result
        except Exception as e:
            # The failure is still a result the policies should see; then the caller gets the error.
            await self.after_call(name, f"{type(e).__name__}: {e}", is_error=True)
            raise
        after = await self.after_call(name, result)
        if not after.proceed:
            raise ToolRefused(after.message)
        return result

    # --- wrapping plain Python tools ---------------------------------------------------------

    def wrap(self, fn: Callable[..., Any], *, name: str | None = None, description: str | None = None) -> Callable[..., Any]:
        """A version of `fn` that goes through AgentShield. Keeps its name, docstring and signature.
        Checks the description once, now; a refused tool is hidden and every call to it refused."""
        tool_name = name or fn.__name__
        signature = inspect.signature(fn)
        self.allow_tool(tool_name, description if description is not None else inspect.getdoc(fn), _schema(signature))

        def arguments(args, kwargs) -> dict[str, Any]:
            try:
                bound = signature.bind(*args, **kwargs)
            except TypeError:
                return {"args": list(args), **kwargs}  # let the tool itself raise the TypeError
            return dict(bound.arguments)

        if inspect.iscoroutinefunction(fn):

            @functools.wraps(fn)
            async def async_tool(*args, **kwargs):
                return await self.call(tool_name, arguments(args, kwargs), lambda: fn(*args, **kwargs))

            tool = async_tool
        else:

            @functools.wraps(fn)
            def sync_tool(*args, **kwargs):
                return _run(self.call, tool_name, arguments(args, kwargs), lambda: fn(*args, **kwargs))

            tool = sync_tool
        tool.agentshield_name = tool_name  # type: ignore[attr-defined]
        return tool

    def tools(self, fns: Iterable[Callable[..., Any]]) -> list[Callable[..., Any]]:
        """Wrap every tool and return the ones the model may see."""
        wrapped = [self.wrap(fn) for fn in fns]
        return [t for t in wrapped if t.agentshield_name not in self.gate.hidden]  # type: ignore[attr-defined]


def _schema(signature: inspect.Signature) -> dict[str, Any]:
    params = [p for p in signature.parameters.values() if p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)]
    return {
        "type": "object",
        "properties": {p.name: {} for p in params},
        "required": [p.name for p in params if p.default is p.empty],
    }


def _run(async_fn: Callable[..., Any], *args: Any) -> Any:
    """Run an async gate call from sync code, on a private event loop.

    Checked before anything runs, never by catching errors afterwards: a tool's own RuntimeError
    must not be mistaken for a loop problem and the tool run twice."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        # No loop in this thread: the normal case for sync code. Run in an empty context: worker threads
        # (asyncio.to_thread, LangGraph's executor) inherit the caller's context variables, and newer anyio
        # reads one of them as "a loop is already running here".
        return contextvars.Context().run(anyio.run, async_fn, *args)
    raise RuntimeError(
        "a sync AgentShield-wrapped tool was called from a thread running an event loop; "
        "use an async tool, or run the sync tool in a worker thread"
    )
