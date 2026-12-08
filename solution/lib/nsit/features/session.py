"""Session state: the turn number and what the person last said."""
from __future__ import annotations

from .. import state
from ..registry import on


def record_prompt(ctx):
    prompt = ctx.event.get("prompt")

    def change(data):
        data["turn"] = int(data.get("turn") or 0) + 1
        data["prompt"] = state.excerpt(prompt) if isinstance(prompt, str) else ""

    state.update(ctx.project, ctx.session_id, change)
    return None


def register():
    on("UserPromptSubmit", record_prompt, order=0)
