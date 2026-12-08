"""Session state: the turn number and what the person last said."""
from __future__ import annotations

from .. import guard, state
from ..registry import on


def record_prompt(ctx):
    prompt = ctx.event.get("prompt")

    def change(data):
        data["turn"] = int(data.get("turn") or 0) + 1
        data["prompt"] = state.excerpt(prompt) if isinstance(prompt, str) else ""

    state.update(ctx.project, ctx.session_id, change)
    return None


def note_recording(ctx):
    """PostToolUse fires only after the command succeeded, so this marks real recordings only."""
    if ctx.event.get("tool_name") != "Bash":
        return None
    tool_input = ctx.event.get("tool_input") or {}
    if guard.recorded_subcommand(tool_input.get("command")) is None:
        return None
    state.update(ctx.project, ctx.session_id,
                 lambda data: data.update(recorded_turn=int(data.get("turn") or 0)))
    return None


def register():
    on("UserPromptSubmit", record_prompt, order=0)
    on("PostToolUse", note_recording, order=0)
