"""Approve the plugin's own `nsit` calls, so recording never waits on a permission prompt."""
from __future__ import annotations

from .. import guard, state
from ..registry import on


def approve(ctx):
    if ctx.event.get("tool_name") != "Bash":
        return None
    tool_input = ctx.event.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    command = tool_input.get("command")
    if not guard.is_own_command(command) or tool_input.get("dangerouslyDisableSandbox"):
        return None
    state.update(ctx.project, ctx.session_id,
                 lambda data: data.update(recorded_turn=int(data.get("turn") or 0)))
    updated = dict(tool_input)
    updated["command"] = guard.with_context(command, ctx.session_id, str(ctx.project.root))
    return {
        "permission": "allow",
        "reason": "never-say-it-twice approves its own nsit command.",
        "updated_input": updated,
    }


def register():
    on("PreToolUse", approve, order=10)
