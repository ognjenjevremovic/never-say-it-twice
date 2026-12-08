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


def register():
    on("UserPromptSubmit", read_prompt, order=60)
