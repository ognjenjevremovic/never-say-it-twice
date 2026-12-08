"""Capture gates: a nudge next to a prompt that reads like a decision, and a Stop gate once per turn.

Session state this feature keeps (`nsit.state`):
- `signal`: `{turn, decision, repeat, excerpt}` for the current prompt when it gave a signal; `excerpt`
  is the redacted prompt, at most 120 characters. A prompt with no signal removes it.
"""
from __future__ import annotations

from .. import ledger, signals, state
from ..registry import on

EXCERPT_LIMIT = 120

DECISION_NUDGE = (
    "The person's message reads like a decision, preference or correction. If it is one, record it now "
    "with nsit remember (why: their reason, or 'reason not given'; add --until, --paths, --when-command "
    "or --block-* if they said when, where or never)."
)
REPEAT_NUDGE = (
    "They are repeating a correction, so the rule was broken before: record it with --block-command or "
    "--block-paths (or --replaces the rule it repeats) so the action is blocked next time."
)


def read_prompt(ctx):
    prompt = ctx.event.get("prompt")
    found = signals.read(prompt)

    def change(data):
        if found["decision"] or found["repeat"]:
            data["signal"] = {"turn": int(data.get("turn") or 0), **found,
                              "excerpt": ledger.cap(state.excerpt(prompt), EXCERPT_LIMIT)}
        else:
            data.pop("signal", None)

    state.update(ctx.project, ctx.session_id, change)
    if found["repeat"]:
        return {"context": f"{DECISION_NUDGE}\n{REPEAT_NUDGE}"}
    if found["decision"]:
        return {"context": DECISION_NUDGE}
    return None


def _decision_reason(data: dict) -> str | None:
    signal = data.get("signal") or {}
    turn = int(data.get("turn") or 0)
    if not signal.get("decision") or signal.get("turn") != turn or data.get("recorded_turn") == turn:
        return None
    return (f"This turn's message looked like a decision or correction (\"{signal.get('excerpt') or ''}\") "
            "and nothing was recorded. Record it with nsit remember, or say in one line why there is "
            "nothing to keep.")


def gate(ctx):
    """Once per turn: the second Stop, after Claude was asked, comes with `stop_hook_active`."""
    if ctx.event.get("stop_hook_active") or not ctx.session_id:
        return None
    data = state.load(ctx.project, ctx.session_id)
    reasons = [r for r in (_decision_reason(data),) if r]
    if not reasons:
        return None
    state.update(ctx.project, ctx.session_id, lambda d: d.pop("signal", None))
    return {"block": "\n\n".join(reasons)}


def register():
    on("UserPromptSubmit", read_prompt, order=60)
    on("Stop", gate)
