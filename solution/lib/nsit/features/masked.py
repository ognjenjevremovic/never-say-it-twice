"""Keep a Bash call whose pipe or `|| true` hid a failure as a failed command (`nsit.masked` decides)."""
from __future__ import annotations

from .. import masked
from ..registry import on
from . import failures


class _FailedCall:
    """The PostToolUse event seen as the PostToolUseFailure event it would have been."""

    def __init__(self, ctx, error: str):
        self.name = "PostToolUseFailure"
        self.event = dict(ctx.event, error=error)
        self.project = ctx.project
        self.session_id = ctx.session_id


def keep_hidden_failure(ctx):
    line = masked.hidden_failure(ctx.event)
    if line is None:
        return None
    return failures.keep_failure(_FailedCall(ctx, line))


def register():
    on("PostToolUse", keep_hidden_failure, order=40)
