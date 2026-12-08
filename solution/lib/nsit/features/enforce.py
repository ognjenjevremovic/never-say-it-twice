"""Enforcement: a rule can name the action that breaks it, and that action is reminded, then blocked.

"Never" rules (`--block-command`, `--block-paths`) block from the start. Detected rules
(`--detect-command`) remind on the first break and block from the second, across sessions.
"""
from __future__ import annotations

import argparse
import re

from .. import guard, ledger
from ..registry import on, rule_option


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


def block_reason(rule: dict) -> str:
    rid = rule.get("id")
    why = str(rule.get("why", "")).strip().rstrip(".")
    return (
        f"Blocked by project memory rule {rid}: {_sentence(str(rule.get('text', '')))} "
        f"Why: {why} ({rule.get('by') or 'the person'}, {str(rule.get('created', ''))[:10]}). "
        f"If the rule is wrong or over: nsit update {rid} … or nsit retire {rid} --why '…'."
    )


def _search(patterns: list, command: str) -> bool:
    for pattern in patterns or []:
        try:
            if re.search(pattern, command):
                return True
        except (re.error, TypeError):
            continue
    return False


def check_bash(ctx):
    if ctx.event.get("tool_name") != "Bash":
        return None
    tool_input = ctx.event.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or guard.is_own_command(command):
        return None
    denied = [r for r in ledger.active(ledger.load(ctx.project))
              if _search((r.get("enforce") or {}).get("block_commands"), command)]
    if not denied:
        return None
    return {"permission": "deny", "reason": "\n\n".join(block_reason(r) for r in denied)}


def register():
    rule_option("--block-command", "block Bash commands matching this regex (repeatable)",
                _store("block_commands"), action="append", type=_regex, metavar="REGEX",
                dest="block_command")
    on("PreToolUse", check_bash, order=30)
