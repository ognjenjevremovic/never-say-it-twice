"""Surface scoped rules once per session, before the action they are about.

A reminder after a tool ran comes too late, so the first matching Bash command is denied once with
the rules as the reason; Claude repeats it knowing them. Surfaced rule ids live in the session state.
"""
from __future__ import annotations

import re

from .. import ledger, render, state
from ..registry import on
from .scope import scope_of

AGAIN = "If the command already follows it, run it again unchanged."
_NSIT = re.compile(r"\s*nsit(?:\s|$)")


def _search(pattern: str, text: str) -> bool:
    try:
        return re.search(pattern, text) is not None
    except re.error:
        return False


def _surface_once(ctx, rules: list) -> list:
    """The rules not yet surfaced in this session, now marked surfaced."""
    fresh = []

    def change(data):
        seen = list(data.get("surfaced") or [])
        for rule in rules:
            if rule["id"] not in seen:
                seen.append(rule["id"])
                fresh.append(rule)
        data["surfaced"] = seen

    if rules:
        state.update(ctx.project, ctx.session_id, change)
    return fresh


def _deny(heading: str, rules: list) -> dict:
    lines = [heading] + [render.rule_line(r) for r in rules] + [AGAIN]
    return {"permission": "deny", "reason": "\n".join(lines)}


def command_gate(ctx):
    if ctx.event.get("tool_name") != "Bash" or not ctx.session_id:
        return None
    command = (ctx.event.get("tool_input") or {}).get("command")
    if not isinstance(command, str) or _NSIT.match(command):
        return None
    matching = [r for r in ledger.active(ledger.load(ctx.project))
                if any(_search(p, command) for p in scope_of(r, "commands"))]
    fresh = _surface_once(ctx, matching)
    if not fresh:
        return None
    return _deny("Project memory for this command (shown once per session):", fresh)


def register():
    on("PreToolUse", command_gate)
