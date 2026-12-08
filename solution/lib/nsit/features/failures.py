"""Learn from failed Bash commands: keep them, pair them with the fix, and count them across sessions.

Session state this feature keeps (`nsit.state`; every list holds at most 10 entries, oldest first,
every string redacted; `command` texts are capped at 200 characters for display, and `key` is the
16-hex-digit `command_key` of the whole command, which is what matching uses):
- `pending_failures`: `[{command, key, signature, at}]`, failed Bash commands not yet fixed or learned.
  `signature` is the error's first line (at most 160 characters); `at` is UTC ISO-8601.
- `pending_lessons`: `[{failed, key, signature, fixed}]`, a failed command and the related command
  that then worked, one entry per failed command. `nsit learn` empties it.
- `notified_failures`: `[{command, key, signature}]`, the repeated failures the session-start notice named.
- `lessons_shown`: `[rule id]`, lessons already used to deny a command this session.
Read them through `pending_failures()` and `pending_lessons()`.
"""
from __future__ import annotations

import hashlib
import re
import shlex

from .. import ledger, masked, patterns, persist, render, state
from ..cli import UsageError
from ..redact import redact
from ..registry import command, on
from . import expiry, remember
from ..related import follows_fix, is_plugin_call, names_a_new_word, normalise, related, shared_words

COMMAND_LIMIT = 200
SIGNATURE_LIMIT = 160
PENDING_LIMIT = 10
SESSIONS_LIMIT = 10
LEDGER_LIMIT = 50
_EXIT_LINE = re.compile(r"^Exit code -?\d+$")


def pending_failures(project, session_id) -> list:
    """`[{command, key, signature, at}]`, oldest first: the session's failed commands not yet fixed."""
    return list(state.load(project, session_id).get("pending_failures") or [])


def pending_lessons(project, session_id) -> list:
    """`[{failed, key, signature, fixed}]`, oldest first: fail-then-fix pairs waiting for `nsit learn`."""
    return list(state.load(project, session_id).get("pending_lessons") or [])


def clear_pending_lessons(project, session_id) -> None:
    """Forget the session's fail-then-fix pairs, e.g. once Claude was asked about them."""
    state.update(project, session_id, lambda data: data.update(pending_lessons=[]))


def clip(text: str, limit: int) -> str:
    """Redact first, then cap, so a cap never cuts a secret in half."""
    return ledger.cap(state.excerpt(text), limit)


def command_key(command: str) -> str:
    """Identifies a whole command, however long: a hash of the full command, redacted and normalised.
    The stored command text is capped for display, so it cannot tell long commands apart."""
    return hashlib.sha256(normalise(redact(normalise(command))).encode("utf-8")).hexdigest()[:16]


def key_of(item: dict, key_field: str = "key", command_field: str = "command") -> str:
    """The key an entry was stored with; entries from before keys existed fall back to their text."""
    return item.get(key_field) or command_key(item.get(command_field) or "")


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


def _lesson_before(project, command: str, shown: list) -> tuple:
    """`(rule, same)`: the newest active lesson from a failure that this command repeats (`same`) or is
    related to without following its fix, and not yet shown this session; `(None, False)` when none."""
    wanted = command_key(command)
    for rule in reversed(ledger.active(ledger.load(project))):
        source = rule.get("source") or {}
        if rule.get("kind") != "lesson" or source.get("type") != "failure" or rule.get("id") in shown:
            continue
        if key_of(source, "command_key") == wanted:
            return rule, True
        failed, fixed = source.get("command") or "", source.get("fixed")
        # A kept fix decides; only without one does a word the lesson names stand in for it (REVIEW-12 P2).
        follows = (follows_fix(failed, fixed, command) if fixed
                   else names_a_new_word(failed, command, rule.get("text") or ""))
        if related(failed, command) and not follows:
            return rule, False
    return None, False


def lesson_for(project, command: str) -> dict | None:
    """The newest active lesson learned from this very command."""
    wanted = command_key(command)
    for rule in reversed(ledger.active(ledger.load(project))):
        source = rule.get("source") or {}
        if (rule.get("kind") == "lesson" and source.get("type") == "failure"
                and key_of(source, "command_key") == wanted):
            return rule
    return None


def stop_repeat(ctx):
    """Deny a command a lesson says fails, or a related one that does not follow the lesson yet, once per
    lesson and session, so the lesson arrives before the action."""
    command = bash_command(ctx)
    if command is None or not ctx.session_id:
        return None
    shown = state.load(ctx.project, ctx.session_id).get("lessons_shown") or []
    rule, same = _lesson_before(ctx.project, command, shown)
    if rule is None:
        return None
    live, ended = expiry.unended(ctx.project, [rule])
    if not live:
        return {"context": "\n".join(ended)}
    state.update(ctx.project, ctx.session_id, lambda data: data.update(
        lessons_shown=(data.get("lessons_shown") or []) + [rule.get("id")]))
    source = rule.get("source") or {}
    error = source.get("error") or "no error kept"
    before = f"This command failed here before ({error})." if same else (
        f"A related command failed here before (`{source.get('command')}`: {error}).")
    return {"permission": "deny", "reason": (
        f"{before} Lesson {rule.get('id')}: "
        f"{render.sentence(rule.get('text'))} Why: {render.sentence(rule.get('why'))} "
        "Run it again unchanged if you are sure it applies now.")}


def keep_failure(ctx):
    command = bash_command(ctx)
    if command is None or ctx.event.get("is_interrupt") is True:
        return None
    entry = {"command": clip(command, COMMAND_LIMIT), "key": command_key(command),
             "signature": signature(ctx.event.get("error") or ""), "at": persist.utc_now()}

    def change(data):
        pending = [p for p in data.get("pending_failures") or []
                   if (key_of(p), p.get("signature")) != (entry["key"], entry["signature"])]
        data["pending_failures"] = (pending + [entry])[-PENDING_LIMIT:]

    state.update(ctx.project, ctx.session_id, change)
    count_failure(ctx.project, ctx.session_id, entry)
    rule = lesson_for(ctx.project, command)
    if rule is None:
        return None
    return {"context": f"Known: lesson {rule.get('id')}: {render.sentence(rule.get('text'))}"}


def count_failure(project, session_id, entry: dict) -> None:
    with ledger.transaction(project) as data:
        failures = data["failures"]
        wanted = (entry["key"], entry["signature"])
        found = next((f for f in failures if (key_of(f), f.get("signature")) == wanted), None)
        if found is None:
            found = {"command": entry["command"], "key": entry["key"], "signature": entry["signature"],
                     "count": 0, "sessions": []}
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
    if command is None or masked.hidden_failure(ctx.event) is not None:
        return None
    fixed, fixed_key = clip(command, COMMAND_LIMIT), command_key(command)

    def change(data):
        pending = data.get("pending_failures") or []
        if not pending:
            return
        lessons = data.get("pending_lessons") or []
        keep = []
        for failure in pending:
            failed, key = failure.get("command") or "", key_of(failure)
            if key == fixed_key:
                continue  # the same command works now: the code changed, not the command
            if related(failed, fixed):
                lessons = [l for l in lessons if key_of(l, "key", "failed") != key]
                lessons.append({"failed": failed, "key": key, "signature": failure.get("signature") or "",
                                "fixed": fixed})
            else:
                keep.append(failure)
        data["pending_failures"] = keep
        data["pending_lessons"] = lessons[-PENDING_LIMIT:]

    if pending_failures(ctx.project, ctx.session_id):
        state.update(ctx.project, ctx.session_id, change)
    return None


NOTICE_LIMIT = 3


def repeated_failures(ctx):
    """Failures seen in two or more sessions that no active lesson explains."""
    data = ledger.load(ctx.project)
    learned = {key_of(r.get("source") or {}, "command_key")
               for r in ledger.active(data) if r.get("kind") == "lesson" and (r.get("source") or {}).get("command")}
    repeated = [f for f in data.get("failures") or []
                if int(f.get("count") or 0) >= 2 and len(f.get("sessions") or []) >= 2
                and key_of(f) not in learned]
    repeated.sort(key=lambda f: (len(f.get("sessions") or []), f.get("last") or ""), reverse=True)
    shown = repeated[:NOTICE_LIMIT]
    if not shown:
        return None
    state.update(ctx.project, ctx.session_id, lambda data: data.update(notified_failures=[
        {"command": f.get("command") or "", "key": key_of(f), "signature": f.get("signature") or ""}
        for f in shown]))
    return {"context": "\n".join(
        f"`{f.get('command')}` failed in {len(f.get('sessions') or [])} sessions ({f.get('signature')}) "
        "and no lesson explains it. When you find how it works here, record it with "
        f"nsit learn '<what works>' --why '<what failed>' --failed {shlex.quote(f.get('command') or '')}."
        for f in shown)}


LEARNED_BY = "Claude"
LEARNED_FROM_FAILURE_BY = "Claude (learned from a failed command)"


def configure_learn(parser) -> None:
    parser.add_argument("text", metavar="WHAT_WORKS", help="what works here, as one sentence")
    parser.add_argument("--why", required=True, metavar="WHAT_FAILED",
                        help="what failed, and how it failed")
    parser.add_argument("--failed", metavar="COMMAND",
                        help="the command that failed, as it ran (default: the one the lesson's words name)")
    remember.add_rule_arguments(parser, by_help=(
        f"who learned it (default: {LEARNED_BY}; {LEARNED_FROM_FAILURE_BY!r} when it explains a failed command)"))


def _candidates(data: dict) -> tuple:
    """Failures a lesson in this session can explain, oldest first, as `{command, signature}`: those the
    session-start notice named, then pending failures, then pending lessons. Also returns the pending ones."""
    pending = [{"command": f.get("command") or "", "key": key_of(f), "signature": f.get("signature") or ""}
               for f in data.get("pending_failures") or []]
    pending += [{"command": l.get("failed") or "", "key": key_of(l, "key", "failed"),
                 "signature": l.get("signature") or "", "fixed": l.get("fixed")}
                for l in data.get("pending_lessons") or []]
    notified = [{"command": f.get("command") or "", "key": key_of(f), "signature": f.get("signature") or ""}
                for f in data.get("notified_failures") or []]

    def unique(items):
        seen, out = set(), []
        for item in reversed(items):
            key = item["key"]
            if item["command"] and key not in seen:
                seen.add(key)
                out.append(item)
        return out[::-1]

    return unique(notified + pending), unique(pending)


def _named_failure(project, failed: str, candidates: list) -> dict:
    """The kept failure `--failed` names, matched after redaction, or a usage error."""
    if not failed.strip():
        raise UsageError("nsit learn: --failed takes the command that failed")
    try:
        patterns.check_one_line(failed, "--failed")
    except ValueError as exc:
        raise UsageError(f"nsit learn: {exc}")
    wanted = command_key(failed)
    # The session's own entries win: a pending lesson knows the fix, the ledger's failure entry does not.
    known = sorted(ledger.load(project).get("failures") or [], key=lambda f: f.get("last") or "") + candidates
    for item in reversed(known):
        if key_of(item) == wanted:
            return {"command": item.get("command"), "key": wanted, "signature": item.get("signature") or "",
                    "fixed": item.get("fixed")}
    raise UsageError(f"nsit learn: --failed {clip(failed, COMMAND_LIMIT)!r} matches no failed command kept here; name it as it ran "
                     "(as the session-start notice shows it), or leave --failed out to keep a chat lesson")


def _explained_failure(args, candidates: list, pending: list) -> dict | None:
    """The failure whose command shares the most words with the lesson, newest first on a tie; with no
    shared word, the only pending failure, if there is exactly one."""
    words = f"{args.text} {args.why}"
    scored = [(shared_words(c["command"], words), i, c) for i, c in enumerate(candidates)]
    best = max(scored, key=lambda t: (t[0], t[1]), default=None)
    if best is not None and best[0] > 0:
        return best[2]
    return pending[0] if len(pending) == 1 else None


def run_learn(args, project) -> int:
    """Keep a lesson whose source is the failure it explains, or the chat when that is unclear."""
    sid = remember.session_id()
    candidates, pending = _candidates(state.load(project, sid))
    if args.failed is not None:
        failure = _named_failure(project, args.failed, candidates)
    else:
        failure = _explained_failure(args, candidates, pending)
    if failure is not None:
        source = {"type": "failure", "session": sid, "command": failure["command"],
                  "command_key": failure["key"], "error": failure["signature"]}
        if failure.get("fixed"):
            source["fixed"] = failure["fixed"]
    else:
        source = {"type": "chat", "session": sid}
    if (args.quote or "").strip():
        source["quote"] = args.quote.strip()
    if not (args.by or "").strip():
        args.by = LEARNED_FROM_FAILURE_BY if failure is not None else LEARNED_BY
    code = remember.keep(project, "lesson", args, source)
    if code == 0 and sid:
        learned = failure["key"] if failure else None

        def change(data):
            data["pending_lessons"] = []
            for field in ("pending_failures", "notified_failures"):
                if field in data:
                    data[field] = [f for f in data[field] or [] if key_of(f) != learned]

        state.update(project, sid, change)
    return code


def register():
    command("learn", "keep a lesson: what works here, after a command that failed", configure_learn, run_learn)
    on("SessionStart", repeated_failures, order=95)
    on("PreToolUse", stop_repeat)
    on("PostToolUseFailure", keep_failure)
    on("PostToolUse", pair_fix)
