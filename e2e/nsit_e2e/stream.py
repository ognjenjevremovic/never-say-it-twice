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
        """Bash calls that carry a command string; checks may read `input["command"]` as text."""
        return [c for c in self.tool_calls if c.name == "Bash" and isinstance(c.input.get("command"), str)]


def _str(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b["text"] for b in content if isinstance(b, dict) and isinstance(b.get("text"), str))
    return ""


def _blocks(event: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The content blocks of an event's message; anything not shaped like that has none."""
    content = _dict(event.get("message")).get("content")
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def _cost(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def parse_stream(raw: str) -> Transcript:
    """Reads the events it knows; any line or field of another shape is skipped, never an error."""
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
        if kind == "assistant":
            for b in _blocks(event):
                if b.get("type") == "text":
                    t.texts.append(_str(b.get("text")))
                elif b.get("type") == "tool_use":
                    call = ToolCall(_str(b.get("id")), _str(b.get("name")), _dict(b.get("input")))
                    calls[call.id] = call
                    t.tool_calls.append(call)
        elif kind == "user":
            for b in _blocks(event):
                use_id = b.get("tool_use_id")
                if b.get("type") == "tool_result" and isinstance(use_id, str) and use_id in calls:
                    calls[use_id].output = _content_text(b.get("content"))
                    calls[use_id].is_error = bool(b.get("is_error"))
        elif kind == "result":
            t.result = _str(event.get("result"))
            t.finished = event.get("subtype") == "success" and not event.get("is_error")
            t.cost_usd = _cost(event.get("total_cost_usd"))
            denials = event.get("permission_denials")
            ids = [_dict(d).get("tool_use_id") for d in denials] if isinstance(denials, list) else []
            t.denied_ids = {i for i in ids if isinstance(i, str)}
    return t
