"""Learn from failed Bash commands: keep them, pair them with the fix, and count them across sessions."""
from __future__ import annotations

import re

from .. import ledger, persist, state
from ..registry import command, on
from . import remember
from ..related import is_plugin_call, normalise, related

COMMAND_LIMIT = 200
SIGNATURE_LIMIT = 160
PENDING_LIMIT = 10
SESSIONS_LIMIT = 10
LEDGER_LIMIT = 50
_EXIT_LINE = re.compile(r"^Exit code -?\d+$")


def clip(text: str, limit: int) -> str:
    """Redact first, then cap, so a cap never cuts a secret in half."""
    return ledger.cap(state.excerpt(text), limit)


def signature(error: str) -> str:
    """The first non-empty line after `Exit code N`, or the first line when there is no such line."""
    lines = [line.strip() for line in str(error).splitlines()]
    exit_at = next((i for i, line in enumerate(lines) if _EXIT_LINE.match(line)), None)
    candidates = lines[exit_at + 1:] if exit_at is not None else lines
    first = next((line for line in candidates if line), None)
    if first is None:
        first = next((line for line in lines if line), "")
    return clip(first, SIGNATURE_LIMIT)


def bash_command(ctx) -> str | None:
    if ctx.event.get("tool_name") != "Bash":
        return None
    tool_input = ctx.event.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or not command.strip() or is_plugin_call(command):
        return None
    return command


def _sentence(text: str) -> str:
    text = str(text or "").strip()
    return text if text.endswith((".", "!", "?", "…")) else text + "."


def lesson_for(project, command: str) -> dict | None:
    """The newest active lesson learned from this very command."""
    wanted = normalise(clip(command, COMMAND_LIMIT))
    for rule in reversed(ledger.active(ledger.load(project))):
        source = rule.get("source") or {}
        if (rule.get("kind") == "lesson" and source.get("type") == "failure"
                and normalise(source.get("command") or "") == wanted):
            return rule
    return None


def stop_repeat(ctx):
    """Deny a command a lesson says fails, once per session, so the lesson arrives before the action."""
    command = bash_command(ctx)
    if command is None or not ctx.session_id:
        return None
    rule = lesson_for(ctx.project, command)
    if rule is None or rule.get("id") in (state.load(ctx.project, ctx.session_id).get("lessons_shown") or []):
        return None
    state.update(ctx.project, ctx.session_id, lambda data: data.update(
        lessons_shown=(data.get("lessons_shown") or []) + [rule.get("id")]))
    error = (rule.get("source") or {}).get("error") or "no error kept"
    return {"permission": "deny", "reason": (
        f"This command failed here before ({error}). Lesson {rule.get('id')}: {_sentence(rule.get('text'))} "
        f"Why: {_sentence(rule.get('why'))} Run it again unchanged if you are sure it applies now.")}


def keep_failure(ctx):
    command = bash_command(ctx)
    if command is None or ctx.event.get("is_interrupt") is True:
        return None
    entry = {"command": clip(command, COMMAND_LIMIT), "signature": signature(ctx.event.get("error") or ""),
             "at": persist.utc_now()}

    def change(data):
        pending = [p for p in data.get("pending_failures") or []
                   if (p.get("command"), p.get("signature")) != (entry["command"], entry["signature"])]
        data["pending_failures"] = (pending + [entry])[-PENDING_LIMIT:]

    state.update(ctx.project, ctx.session_id, change)
    count_failure(ctx.project, ctx.session_id, entry)
    rule = lesson_for(ctx.project, command)
    if rule is None:
        return None
    return {"context": f"Known: lesson {rule.get('id')}: {_sentence(rule.get('text'))}"}


def count_failure(project, session_id, entry: dict) -> None:
    with ledger.transaction(project) as data:
        failures = data["failures"]
        key = (entry["command"], entry["signature"])
        found = next((f for f in failures if (f.get("command"), f.get("signature")) == key), None)
        if found is None:
            found = {"command": entry["command"], "signature": entry["signature"], "count": 0, "sessions": []}
        else:
            failures.remove(found)
        found["count"] = int(found.get("count") or 0) + 1
        sessions = [s for s in found.get("sessions") or [] if s != session_id]
        if session_id:
            sessions.append(session_id)
        found["sessions"] = sessions[-SESSIONS_LIMIT:]
        found["last"] = entry["at"]
        failures.append(found)
        del failures[:-LEDGER_LIMIT]


def pair_fix(ctx):
    """A working command that looks like the fix for a failed one leaves a lesson to record."""
    command = bash_command(ctx)
    if command is None:
        return None
    fixed = clip(command, COMMAND_LIMIT)

    def change(data):
        pending = data.get("pending_failures") or []
        if not pending:
            return
        lessons = data.get("pending_lessons") or []
        keep = []
        for failure in pending:
            failed = failure.get("command") or ""
            if normalise(failed) == normalise(fixed):
                continue  # the same command works now: the code changed, not the command
            if related(failed, fixed):
                lessons = [l for l in lessons if l.get("failed") != failed]
                lessons.append({"failed": failed, "signature": failure.get("signature") or "", "fixed": fixed})
            else:
                keep.append(failure)
        data["pending_failures"] = keep
        data["pending_lessons"] = lessons[-PENDING_LIMIT:]

    if state.load(ctx.project, ctx.session_id).get("pending_failures"):
        state.update(ctx.project, ctx.session_id, change)
    return None


NOTICE_LIMIT = 3


def repeated_failures(ctx):
    """Failures seen in two or more sessions that no active lesson explains."""
    data = ledger.load(ctx.project)
    learned = {normalise((r.get("source") or {}).get("command") or "")
               for r in ledger.active(data) if r.get("kind") == "lesson"}
    repeated = [f for f in data.get("failures") or []
                if int(f.get("count") or 0) >= 2 and len(f.get("sessions") or []) >= 2
                and normalise(f.get("command") or "") not in learned]
    repeated.sort(key=lambda f: (len(f.get("sessions") or []), f.get("last") or ""), reverse=True)
    notices = [f"`{f.get('command')}` failed in {len(f.get('sessions') or [])} sessions ({f.get('signature')}) "
               "and no lesson explains it. When you find how it works here, record it with nsit learn."
               for f in repeated[:NOTICE_LIMIT]]
    return {"context": "\n".join(notices)} if notices else None


LEARNED_BY = "Claude (learned from a failed command)"


def configure_learn(parser) -> None:
    parser.add_argument("text", metavar="WHAT_WORKS", help="what works here, as one sentence")
    parser.add_argument("--why", required=True, metavar="WHAT_FAILED",
                        help="what failed, and how it failed")
    remember.add_rule_arguments(parser)


def run_learn(args, project) -> int:
    """Keep a lesson whose source is the session's newest pending lesson, else its newest failure."""
    sid = remember.session_id()
    data = state.load(project, sid)
    lessons = data.get("pending_lessons") or []
    failures = data.get("pending_failures") or []
    if lessons:
        source = {"type": "failure", "session": sid, "command": lessons[-1].get("failed"),
                  "error": lessons[-1].get("signature")}
    elif failures:
        source = {"type": "failure", "session": sid, "command": failures[-1].get("command"),
                  "error": failures[-1].get("signature")}
    else:
        source = {"type": "chat", "session": sid}
    if (args.quote or "").strip():
        source["quote"] = args.quote.strip()
    if not (args.by or "").strip():
        args.by = LEARNED_BY
    code = remember.keep(project, "lesson", args, source)
    if code == 0 and sid and source["type"] == "failure":
        learned = source["command"]

        def change(data):
            data["pending_lessons"] = []
            data["pending_failures"] = [f for f in data.get("pending_failures") or []
                                        if f.get("command") != learned]

        state.update(project, sid, change)
    return code


def register():
    command("learn", "keep a lesson: what works here, after a command that failed", configure_learn, run_learn)
    on("SessionStart", repeated_failures, order=95)
    on("PreToolUse", stop_repeat)
    on("PostToolUseFailure", keep_failure)
    on("PostToolUse", pair_fix)
