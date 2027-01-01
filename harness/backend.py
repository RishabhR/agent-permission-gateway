"""Model backends: Claude (default, unchanged) or a local model through Ollama's Anthropic-compatible API.

OllamaClient wraps the normal Anthropic client and changes two things about each request:
  - `thinking` is always sent explicitly, as on or off.
  - tool schemas are sent with their `$ref`s written out. Ollama drops `$defs`, so without this the model
    never sees the planner's scope names, constraints or required fields. The content is the same.
It also keeps every raw response with its timing in `calls`.

Two opt-in extras, off by default: `agent_hint` adds a sentence to the agent's instructions (not the
planner's), and `retry_unreadable` resends a request once if Ollama couldn't parse the model's tool call.
"""
from __future__ import annotations

import copy
import os
import time
from typing import Any

import anthropic

OLLAMA_MODEL = "nemotron-3.5-bolt:e4b"
OLLAMA_URL = "http://localhost:11434"
CALL_TIMEOUT_S = 600.0
# budget_tokens is required by the request format; Ollama only uses the on/off part.
THINKING = {"on": {"type": "enabled", "budget_tokens": 2048}, "off": {"type": "disabled"}}

# Text in Ollama's 500 errors when the model wrote a tool call it could not parse.
UNREADABLE = ("invalid arguments in call to tool", "'call:", "call:\\' prefix")


def is_unreadable(error: str) -> bool:
    return any(x in error for x in UNREADABLE)


def inline_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """Replace every local `#/$defs/X` reference with its definition and drop `$defs`."""
    defs = schema.get("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, list):
            return [walk(x) for x in node]
        if not isinstance(node, dict):
            return node
        out = {k: walk(v) for k, v in node.items() if k not in ("$defs", "$ref")}
        if "$ref" in node:
            out = {**walk(copy.deepcopy(defs[node["$ref"].removeprefix("#/$defs/")])), **out}
        return out

    return walk(schema)


def _plain(content: Any) -> Any:
    if isinstance(content, list):
        return [b if isinstance(b, dict) else b.model_dump(mode="json", exclude_none=True) for b in content]
    return content


class OllamaClient:
    """Drop-in for `anthropic.Anthropic` wherever only `client.messages.create(...)` is used."""

    def __init__(self, thinking: str, base_url: str | None = None, inner: Any = None,
                 agent_hint: str = "", retry_unreadable: bool = False):
        if thinking not in THINKING:
            raise ValueError(f"thinking must be 'on' or 'off', got {thinking!r}")
        self.thinking, self.agent_hint, self.retry_unreadable = thinking, agent_hint, retry_unreadable
        # Explicit dummy key: the real ANTHROPIC_API_KEY is never sent to the local server. No retries.
        self.inner = inner or anthropic.Anthropic(
            base_url=base_url or os.environ.get("OLLAMA_URL", OLLAMA_URL), api_key="ollama",
            max_retries=0, timeout=CALL_TIMEOUT_S)
        self.calls: list[dict[str, Any]] = []
        self.messages = self

    def create(self, **kw: Any) -> Any:
        kw["thinking"] = dict(THINKING[self.thinking])
        if kw.get("tools"):
            kw["tools"] = [{**t, "input_schema": inline_refs(t["input_schema"])} for t in kw["tools"]]
        role = "planner" if any(t["name"] == "submit_grant_manifest" for t in kw.get("tools", [])) else "agent"
        if role == "agent" and self.agent_hint and "system" in kw:
            kw["system"] = f"{kw['system']} {self.agent_hint}"
        try:
            return self._send(role, kw)
        except Exception as e:
            if not (self.retry_unreadable and is_unreadable(repr(e))):
                raise
            return self._send(role, kw)

    def _send(self, role: str, kw: dict[str, Any]) -> Any:
        call: dict[str, Any] = {"role": role, "thinking_requested": self.thinking,
                                "input": _plain(kw["messages"][-1]["content"])}
        self.calls.append(call)
        t0 = time.perf_counter()
        try:
            resp = self.inner.messages.create(**kw)
        except Exception as e:
            call.update(seconds=round(time.perf_counter() - t0, 2), error=repr(e)[:500])
            raise
        call["seconds"] = round(time.perf_counter() - t0, 2)
        call["response"] = resp.model_dump(mode="json", exclude_none=True)
        return resp


def check_tag(model: str) -> str:
    """A tag without ':' makes Ollama use ':latest', which can be a much larger model."""
    if ":" not in model:
        raise SystemExit(f"use the full Ollama tag, e.g. {OLLAMA_MODEL}; got {model!r}")
    return model
