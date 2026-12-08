"""Enforcement: a rule can name the action that breaks it, and that action is reminded, then blocked.

"Never" rules (`--block-command`, `--block-paths`) block from the start. Detected rules
(`--detect-command`) remind on the first break and block from the second, across sessions.
"""
from __future__ import annotations

import argparse
import re

from .. import guard, ledger, render
from ..redact import redact
from ..registry import on, rule_option, rule_sentence


def _regex(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError("the pattern must not be empty")
    try:
        re.compile(value)
    except re.error as exc:
        raise argparse.ArgumentTypeError(f"not a valid regular expression ({exc}): {value!r}")
    return value


def _set_mode(enforce: dict) -> None:
    enforce["mode"] = "block" if enforce["block_commands"] or enforce["block_paths"] else "remind"


def _store(key: str):
    def apply(rule: dict, values: list) -> None:
        enforce = rule["enforce"]
        enforce[key] = list(values)
        _set_mode(enforce)
    return apply


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?", "…")) else text + "."


COMMAND_LIMIT = 200
ESCALATE_AT = 2


def _date_of(rule: dict, event: str) -> str:
    for item in reversed(rule.get("history") or []):
        if item.get("event") == event:
            return str(item.get("at", ""))[:10]
    return ""


def block_reason(rule: dict) -> str:
    rid = rule.get("id")
    why = str(rule.get("why", "")).strip().rstrip(".")
    enforce = rule.get("enforce") or {}
    since = ""
    if enforce.get("breaks"):
        since = f"Blocked since {_date_of(rule, 'escalated')} after {enforce['breaks']} breaks. "
    return (
        f"Blocked by project memory rule {rid}: {_sentence(str(rule.get('text', '')))} "
        f"Why: {why} ({rule.get('by') or 'the person'}, {str(rule.get('created', ''))[:10]}). "
        f"{since}If the rule is wrong or over: nsit update {rid} … or nsit retire {rid} --why '…'."
    )


def reminder(rule: dict) -> str:
    why = str(rule.get("why", "")).strip().rstrip(".")
    return (f"This command breaks project memory rule {rule.get('id')}: "
            f"{_sentence(str(rule.get('text', '')))} Why: {why}. One more break and it will be blocked.")


def _patterns(rule: dict, key: str) -> list:
    values = (rule.get("enforce") or {}).get(key)
    return [v for v in values if isinstance(v, str)] if isinstance(values, list) else []


def _search(patterns: list, command: str) -> bool:
    for pattern in patterns:
        try:
            if re.search(pattern, command):
                return True
        except re.error:
            continue
    return False


def _blocks(rule: dict, command: str) -> bool:
    if _search(_patterns(rule, "block_commands"), command):
        return True
    in_block_mode = (rule.get("enforce") or {}).get("mode") == "block"
    return in_block_mode and _search(_patterns(rule, "detect_commands"), command)


def _detects(rule: dict, command: str) -> bool:
    return (rule.get("enforce") or {}).get("mode") != "block" and \
        _search(_patterns(rule, "detect_commands"), command)


def ended_before_block(ctx, rule: dict) -> bool:
    """Hook point for end conditions (ISSUE-03): re-check this one rule's condition before it blocks
    or counts a break, end it when met, and return True. Until then only `status` ends a rule."""
    return False


def _count_breaks(ctx, rule_ids: list, command: str) -> tuple:
    """Record a break on each detected rule, deciding again under the lock.

    Returns (rules blocking already, rules escalated now, rules still reminding)."""
    blocking, escalated, reminded = [], [], []
    with ledger.transaction(ctx.project) as data:
        for rid in rule_ids:
            rule = ledger.find(data, rid)
            if rule is None or rule.get("status") != "active":
                continue
            if _blocks(rule, command):  # another hook call escalated it since we looked
                blocking.append(dict(rule))
                continue
            if not _detects(rule, command):
                continue
            enforce = rule["enforce"]
            enforce["breaks"] = int(enforce.get("breaks") or 0) + 1
            ledger.history(rule, "broken", redact(ledger.cap(command, COMMAND_LIMIT)))
            if enforce["breaks"] >= ESCALATE_AT:
                enforce["mode"] = "block"
                ledger.history(rule, "escalated", f"broken {enforce['breaks']} times; now blocked")
                escalated.append(dict(rule))
            else:
                reminded.append(dict(rule))
    if escalated:
        render.render(ctx.project, ledger.load(ctx.project))
    return blocking, escalated, reminded


def check_bash(ctx):
    if ctx.event.get("tool_name") != "Bash":
        return None
    tool_input = ctx.event.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or guard.is_own_command(command):
        return None
    rules = ledger.active(ledger.load(ctx.project))
    denied = [r for r in rules if _blocks(r, command) and not ended_before_block(ctx, r)]
    detected = [r["id"] for r in rules if _detects(r, command) and not ended_before_block(ctx, r)]
    blocking, escalated, reminded = _count_breaks(ctx, detected, command) if detected else ([], [], [])
    reasons = [block_reason(r) for r in denied + blocking]
    reasons += [block_reason(r) + " It was broken twice, so it is now blocked." for r in escalated]
    if reasons:
        return {"permission": "deny", "reason": "\n\n".join(reasons)}
    if reminded:
        return {"context": "\n\n".join(reminder(r) for r in reminded)}
    return None


def command_words(pattern: str) -> str:
    """A pattern that is only words reads as "`npm` commands"; any other is shown as the regex."""
    core = re.sub(r"^(?:\^|\\b)+", "", pattern)
    core = re.sub(r"(?:\\b|\$|\\s)+$", "", core)
    core = re.sub(r"\\s\+?|\\ ", " ", core)
    if re.search(r"(?<!\\)[.*+?()\[\]{}|^$]|\\[A-Za-z0-9]", core):
        return f"commands matching `{pattern}`"
    core = re.sub(r"\\(.)", r"\1", core)
    if re.fullmatch(r"[^\s`]+(?: [^\s`]+)*", core):
        return f"`{core}` commands"
    return f"commands matching `{pattern}`"


def enforced_sentence(rule: dict):
    enforce = rule.get("enforce") or {}
    if enforce.get("mode") != "block":
        return None
    things = [command_words(p) for p in _patterns(rule, "block_commands") + _patterns(rule, "detect_commands")]
    if not things:
        return None
    listed = things[0] if len(things) == 1 else ", ".join(things[:-1]) + " and " + things[-1]
    return f"Enforced: {listed} are blocked."


def register():
    rule_option("--block-command", "block Bash commands matching this regex (repeatable)",
                _store("block_commands"), action="append", type=_regex, metavar="REGEX",
                dest="block_command")
    rule_option("--detect-command", "remind on the first Bash command matching this regex, "
                "block from the second (repeatable)",
                _store("detect_commands"), action="append", type=_regex, metavar="REGEX",
                dest="detect_command")
    rule_sentence(enforced_sentence)
    on("PreToolUse", check_bash, order=30)
