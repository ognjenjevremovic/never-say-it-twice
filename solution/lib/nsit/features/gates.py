"""Capture gates: a nudge next to a prompt that reads like a decision, and a Stop gate once per turn.

Session state this feature keeps (`nsit.state`):
- `signal`: `{turn, decision, repeat, excerpt}` for the current prompt when it gave a signal; `excerpt`
  is the redacted prompt, at most 120 characters. A prompt with no signal removes it.
- `learned_turn`: the last turn in which `nsit learn` succeeded. (`recorded_turn`, from the session
  feature, counts every recording subcommand; the lesson gate wants `learn` only.)
"""
from __future__ import annotations

import shlex

from .. import guard, ledger, signals, state
from ..registry import on
from . import failures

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


def note_learn(ctx):
    """PostToolUse fires only after the command succeeded."""
    if ctx.event.get("tool_name") != "Bash":
        return None
    if guard.recorded_subcommand((ctx.event.get("tool_input") or {}).get("command")) != "learn":
        return None
    state.update(ctx.project, ctx.session_id,
                 lambda data: data.update(learned_turn=int(data.get("turn") or 0)))
    return None


def _lesson_reasons(project, session_id, data: dict) -> list:
    if data.get("learned_turn") == int(data.get("turn") or 0):
        return []
    # --failed keeps the lesson tied to its failure after the gate empties the pending lessons.
    return [f"`{p.get('failed')}` failed ({p.get('signature')}) and `{p.get('fixed')}` then worked. If that is "
            "how this project works, record it with nsit learn '<what works>' --why '<what failed>' "
            f"--failed {shlex.quote(p.get('failed') or '')}; if it was a one-off, say so in one line."
            for p in failures.pending_lessons(project, session_id)]


def gate(ctx):
    """Once per turn: the second Stop, after Claude was asked, comes with `stop_hook_active`."""
    if ctx.event.get("stop_hook_active") or not ctx.session_id:
        return None
    data = state.load(ctx.project, ctx.session_id)
    reasons = [r for r in (_decision_reason(data),) if r]
    reasons += _lesson_reasons(ctx.project, ctx.session_id, data)
    if not reasons:
        return None
    state.update(ctx.project, ctx.session_id, lambda d: d.pop("signal", None))
    failures.clear_pending_lessons(ctx.project, ctx.session_id)
    return {"block": "\n\n".join(reasons)}


def register():
    on("UserPromptSubmit", read_prompt, order=60)
    on("PostToolUse", note_learn, order=0)
    on("Stop", gate)
