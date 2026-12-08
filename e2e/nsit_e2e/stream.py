"""Reads `claude -p --output-format stream-json --verbose` output into a transcript."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set


@dataclass
class ToolCall:
    id: str
    name: str
    input: Dict[str, Any]
    output: Optional[str] = None
    is_error: bool = False

    @property
    def ok(self) -> bool:
        return self.output is not None and not self.is_error


@dataclass
class Transcript:
    session_id: Optional[str] = None
    result: str = ""
    finished: bool = False
    cost_usd: float = 0.0
    seconds: float = 0.0
    tool_calls: List[ToolCall] = field(default_factory=list)
    texts: List[str] = field(default_factory=list)
    denied_ids: Set[str] = field(default_factory=set)

    @property
    def text(self) -> str:
        return "\n".join(self.texts + [self.result])

    def bash(self) -> List[ToolCall]:
        return [c for c in self.tool_calls if c.name == "Bash"]


def _content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict))
    return ""


def parse_stream(raw: str) -> Transcript:
    t = Transcript()
    calls: Dict[str, ToolCall] = {}
    for raw_line in raw.splitlines():
        try:
            event = json.loads(raw_line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        kind = event.get("type")
        if t.session_id is None and isinstance(event.get("session_id"), str):
            t.session_id = event["session_id"]
        blocks = (event.get("message") or {}).get("content") or []
        if kind == "assistant":
            for b in blocks:
                if b.get("type") == "text":
                    t.texts.append(b.get("text", ""))
                elif b.get("type") == "tool_use":
                    call = ToolCall(b.get("id", ""), b.get("name", ""), b.get("input") or {})
                    calls[call.id] = call
                    t.tool_calls.append(call)
        elif kind == "user" and isinstance(blocks, list):
            for b in blocks:
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in calls:
                    call = calls[b["tool_use_id"]]
                    call.output = _content_text(b.get("content"))
                    call.is_error = bool(b.get("is_error"))
        elif kind == "result":
            t.result = event.get("result") or ""
            t.finished = event.get("subtype") == "success" and not event.get("is_error")
            t.cost_usd = float(event.get("total_cost_usd") or 0)
            t.denied_ids = {d.get("tool_use_id") for d in event.get("permission_denials") or []}
    return t
