"""Provider-agnostic LLM interface with native tool calling.

Supports:
- OpenAI & OpenAI-compatible APIs (OpenAI, Groq, Together, vLLM, LM Studio, etc.)
- Google Gemini (Generative Language REST API)
- Anthropic Claude (Messages API)
- Ollama (local /api/chat tool calling)

Uses Python's standard library (`urllib.request`) so it works with zero mandatory
third-party SDK dependencies.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class ToolSpec:
    """Provider-agnostic JSON-Schema tool specification."""

    name: str
    description: str
    parameters: Mapping[str, Any]


@dataclass(frozen=True)
class ToolCall:
    """A single tool invocation requested by the LLM."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Message:
    """Normalized conversation message shared across all providers."""

    role: str  # "system" | "user" | "assistant" | "tool"
    content: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    name: str | None = None


@dataclass(frozen=True)
class LLMResponse:
    """Normalized response from any LLM provider."""

    content: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    model: str = ""
    raw: Mapping[str, Any] = field(default_factory=dict)


class LLMProviderError(RuntimeError):
    """Raised when an LLM provider request fails or returns an invalid payload."""


def _post_json(
    url: str,
    payload: Mapping[str, Any],
    headers: Mapping[str, str],
    timeout: int = 60,
) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=dict(headers), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise LLMProviderError(f"HTTP {exc.code} from {url}: {body}") from exc
    except urllib.error.URLError as exc:
        raise LLMProviderError(f"Connection error to {url}: {exc.reason}") from exc

    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LLMProviderError(f"Invalid JSON from {url}: {raw[:300]}") from exc


class LLMProvider(ABC):
    """Abstract base class for any chat + tool-calling LLM provider."""

    provider_name: str = "base"

    @abstractmethod
    def generate(
        self,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec] = (),
        *,
        temperature: float = 0.0,
    ) -> LLMResponse:
        """Generate the next assistant turn given message history and available tools."""


class OpenAIProvider(LLMProvider):
    """OpenAI and OpenAI-compatible Chat Completions API provider."""

    provider_name = "openai"

    def __init__(
        self,
        *,
        model: str = "gpt-4o-mini",
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: int = 60,
    ) -> None:
        self.model = model
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.base_url = (base_url or os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.timeout = timeout
        if not self.api_key:
            raise LLMProviderError("OpenAIProvider requires api_key or OPENAI_API_KEY.")

    def generate(
        self,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec] = (),
        *,
        temperature: float = 0.0,
    ) -> LLMResponse:
        api_messages: list[dict[str, Any]] = []
        for msg in messages:
            if msg.role == "tool":
                api_messages.append({
                    "role": "tool",
                    "tool_call_id": msg.tool_call_id or "",
                    "content": msg.content,
                })
            elif msg.role == "assistant" and msg.tool_calls:
                api_messages.append({
                    "role": "assistant",
                    "content": msg.content or None,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.name,
                                "arguments": json.dumps(tc.arguments),
                            },
                        }
                        for tc in msg.tool_calls
                    ],
                })
            else:
                api_messages.append({"role": msg.role, "content": msg.content})

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": api_messages,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": dict(t.parameters),
                    },
                }
                for t in tools
            ]

        raw = _post_json(
            f"{self.base_url}/chat/completions",
            payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            timeout=self.timeout,
        )
        choices = raw.get("choices") or []
        if not choices:
            raise LLMProviderError(f"OpenAI response contained no choices: {raw}")

        msg_data = choices[0].get("message") or {}
        content = msg_data.get("content") or ""
        parsed_calls: list[ToolCall] = []
        for tc in msg_data.get("tool_calls") or []:
            fn = tc.get("function") or {}
            args_raw = fn.get("arguments", "{}")
            args = json.loads(args_raw) if isinstance(args_raw, str) else dict(args_raw)
            parsed_calls.append(
                ToolCall(
                    id=tc.get("id") or f"call_{uuid.uuid4().hex[:8]}",
                    name=fn["name"],
                    arguments=args,
                )
            )
        return LLMResponse(
            content=content,
            tool_calls=tuple(parsed_calls),
            model=raw.get("model", self.model),
            raw=raw,
        )


class GeminiProvider(LLMProvider):
    """Google Gemini Generative Language REST API provider."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        model: str = "gemini-2.5-flash",
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: int = 60,
    ) -> None:
        self.model = model
        self.api_key = api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        self.base_url = (base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
        self.timeout = timeout
        if not self.api_key:
            raise LLMProviderError("GeminiProvider requires api_key, GEMINI_API_KEY, or GOOGLE_API_KEY.")

    def generate(
        self,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec] = (),
        *,
        temperature: float = 0.0,
    ) -> LLMResponse:
        system_parts: list[dict[str, str]] = []
        contents: list[dict[str, Any]] = []

        for msg in messages:
            if msg.role == "system":
                system_parts.append({"text": msg.content})
            elif msg.role == "user":
                contents.append({"role": "user", "parts": [{"text": msg.content}]})
            elif msg.role == "assistant":
                parts: list[dict[str, Any]] = []
                if msg.content:
                    parts.append({"text": msg.content})
                for tc in msg.tool_calls:
                    parts.append({"functionCall": {"name": tc.name, "args": tc.arguments}})
                if parts:
                    contents.append({"role": "model", "parts": parts})
            elif msg.role == "tool":
                try:
                    resp_obj: Any = json.loads(msg.content)
                    if not isinstance(resp_obj, dict):
                        resp_obj = {"result": resp_obj}
                except json.JSONDecodeError:
                    resp_obj = {"result": msg.content}
                contents.append({
                    "role": "user",
                    "parts": [{
                        "functionResponse": {
                            "name": msg.name or "tool",
                            "response": resp_obj,
                        }
                    }],
                })

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {"temperature": temperature},
        }
        if system_parts:
            payload["systemInstruction"] = {"parts": system_parts}
        if tools:
            payload["tools"] = [{
                "functionDeclarations": [
                    {
                        "name": t.name,
                        "description": t.description,
                        "parameters": dict(t.parameters),
                    }
                    for t in tools
                ]
            }]

        url = f"{self.base_url}/models/{self.model}:generateContent?key={self.api_key}"
        raw = _post_json(url, payload, headers={"Content-Type": "application/json"}, timeout=self.timeout)

        candidates = raw.get("candidates") or []
        if not candidates:
            raise LLMProviderError(f"Gemini response contained no candidates: {raw}")

        parts = (candidates[0].get("content") or {}).get("parts") or []
        text_chunks: list[str] = []
        parsed_calls: list[ToolCall] = []
        for part in parts:
            if "text" in part:
                text_chunks.append(part["text"])
            elif "functionCall" in part:
                fc = part["functionCall"]
                parsed_calls.append(
                    ToolCall(
                        id=f"gemini_{uuid.uuid4().hex[:8]}",
                        name=fc["name"],
                        arguments=dict(fc.get("args") or {}),
                    )
                )

        return LLMResponse(
            content="\n".join(text_chunks).strip(),
            tool_calls=tuple(parsed_calls),
            model=self.model,
            raw=raw,
        )


class AnthropicProvider(LLMProvider):
    """Anthropic Claude Messages API provider."""

    provider_name = "anthropic"

    def __init__(
        self,
        *,
        model: str = "claude-3-5-sonnet-latest",
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: int = 60,
        max_tokens: int = 2048,
    ) -> None:
        self.model = model
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        self.base_url = (base_url or "https://api.anthropic.com/v1").rstrip("/")
        self.timeout = timeout
        self.max_tokens = max_tokens
        if not self.api_key:
            raise LLMProviderError("AnthropicProvider requires api_key or ANTHROPIC_API_KEY.")

    def generate(
        self,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec] = (),
        *,
        temperature: float = 0.0,
    ) -> LLMResponse:
        system_chunks: list[str] = []
        api_messages: list[dict[str, Any]] = []

        for msg in messages:
            if msg.role == "system":
                system_chunks.append(msg.content)
            elif msg.role == "user":
                api_messages.append({"role": "user", "content": msg.content})
            elif msg.role == "assistant":
                blocks: list[dict[str, Any]] = []
                if msg.content:
                    blocks.append({"type": "text", "text": msg.content})
                for tc in msg.tool_calls:
                    blocks.append({
                        "type": "tool_use",
                        "id": tc.id,
                        "name": tc.name,
                        "input": tc.arguments,
                    })
                api_messages.append({"role": "assistant", "content": blocks or msg.content})
            elif msg.role == "tool":
                api_messages.append({
                    "role": "user",
                    "content": [{
                        "type": "tool_result",
                        "tool_use_id": msg.tool_call_id or "",
                        "content": msg.content,
                    }],
                })

        payload: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": temperature,
            "messages": api_messages,
        }
        if system_chunks:
            payload["system"] = "\n\n".join(system_chunks)
        if tools:
            payload["tools"] = [
                {
                    "name": t.name,
                    "description": t.description,
                    "input_schema": dict(t.parameters),
                }
                for t in tools
            ]

        raw = _post_json(
            f"{self.base_url}/messages",
            payload,
            headers={
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
            timeout=self.timeout,
        )

        text_chunks: list[str] = []
        parsed_calls: list[ToolCall] = []
        for block in raw.get("content") or []:
            if block.get("type") == "text":
                text_chunks.append(block.get("text", ""))
            elif block.get("type") == "tool_use":
                parsed_calls.append(
                    ToolCall(
                        id=block.get("id") or f"anthropic_{uuid.uuid4().hex[:8]}",
                        name=block["name"],
                        arguments=dict(block.get("input") or {}),
                    )
                )

        return LLMResponse(
            content="\n".join(text_chunks).strip(),
            tool_calls=tuple(parsed_calls),
            model=raw.get("model", self.model),
            raw=raw,
        )


class OllamaProvider(LLMProvider):
    """Local Ollama /api/chat provider with tool calling."""

    provider_name = "ollama"

    def __init__(
        self,
        *,
        model: str = "llama3.1",
        base_url: str | None = None,
        timeout: int = 120,
    ) -> None:
        self.model = model
        self.base_url = (base_url or os.getenv("OLLAMA_HOST") or "http://localhost:11434").rstrip("/")
        self.timeout = timeout

    def generate(
        self,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec] = (),
        *,
        temperature: float = 0.0,
    ) -> LLMResponse:
        api_messages: list[dict[str, Any]] = []
        for msg in messages:
            entry: dict[str, Any] = {"role": msg.role, "content": msg.content}
            if msg.role == "assistant" and msg.tool_calls:
                entry["tool_calls"] = [
                    {"function": {"name": tc.name, "arguments": tc.arguments}}
                    for tc in msg.tool_calls
                ]
            api_messages.append(entry)

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": api_messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": dict(t.parameters),
                    },
                }
                for t in tools
            ]

        raw = _post_json(
            f"{self.base_url}/api/chat",
            payload,
            headers={"Content-Type": "application/json"},
            timeout=self.timeout,
        )
        msg_data = raw.get("message") or {}
        parsed_calls: list[ToolCall] = []
        for tc in msg_data.get("tool_calls") or []:
            fn = tc.get("function") or {}
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                args = json.loads(args)
            parsed_calls.append(
                ToolCall(
                    id=f"ollama_{uuid.uuid4().hex[:8]}",
                    name=fn["name"],
                    arguments=dict(args),
                )
            )
        return LLMResponse(
            content=msg_data.get("content") or "",
            tool_calls=tuple(parsed_calls),
            model=raw.get("model", self.model),
            raw=raw,
        )


DEFAULT_MODELS: dict[str, str] = {
    "openai": "gpt-4o-mini",
    "gemini": "gemini-2.5-flash",
    "anthropic": "claude-3-5-sonnet-latest",
    "ollama": "llama3.1",
}


def create_provider(
    provider: str,
    *,
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    timeout: int = 60,
) -> LLMProvider:
    """Factory that instantiates an LLMProvider by name."""
    name = provider.strip().lower()
    chosen_model = model or DEFAULT_MODELS.get(name)
    if name == "openai":
        return OpenAIProvider(model=chosen_model or "gpt-4o-mini", api_key=api_key, base_url=base_url, timeout=timeout)
    if name == "gemini":
        return GeminiProvider(model=chosen_model or "gemini-2.5-flash", api_key=api_key, base_url=base_url, timeout=timeout)
    if name == "anthropic":
        return AnthropicProvider(model=chosen_model or "claude-3-5-sonnet-latest", api_key=api_key, base_url=base_url, timeout=timeout)
    if name == "ollama":
        return OllamaProvider(model=chosen_model or "llama3.1", base_url=base_url, timeout=timeout)
    raise ValueError(
        f"Unsupported LLM provider '{provider}'. Choose from: {', '.join(sorted(DEFAULT_MODELS))}."
    )
