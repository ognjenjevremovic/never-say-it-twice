"""Failures a shell hid: `npm test 2>&1 | tail -30` exits 0 when `tail` does, whatever the tests did."""
from __future__ import annotations

import posixpath
import re

from .related import _is_operator, _main_command, _tokens, simple_commands

FILTERS = frozenset("tail head grep less more cat tee sed awk sort uniq wc cut".split())
OUTPUT_LIMIT = 200_000
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_COUNTS = (
    re.compile(r"^\s*#\s*fail\s+(\d+)\b"),
    re.compile(r"\b(\d+)\s+(?:failed|failing)\b"),
    re.compile(r"\bFAILED \(failures=(\d+)"),
    re.compile(r"\berrors=(\d+)"),
)
_PHRASES = ("npm ERR!", "ERR_PNPM_", "error Command failed with exit code", "Traceback (most recent call last)",
            "command not found", "ELIFECYCLE", "Cannot find module", "SyntaxError:")


def _separators(command: str) -> list:
    """The operators that join simple commands (`|`, `||`, `&&`, `;`, `&`), redirections left out."""
    return [t for t in _tokens(command) if _is_operator(t) and "<" not in t and ">" not in t]


def status_masked(command: str) -> bool:
    """The exit status says nothing about the first command: the last stage is an output filter, or the
    line ends in `|| true` or `; true`."""
    commands, separators = simple_commands(command), _separators(command)
    if len(commands) < 2 or not separators:
        return False
    last, joined_by = commands[-1], separators[-1]
    if last == ["true"] and joined_by in ("||", ";"):
        return True
    return joined_by in ("|", "|&") and posixpath.basename(last[0]) in FILTERS


def _is_plugin(words: list) -> bool:
    return bool(words) and posixpath.basename(words[0]) == "nsit"


def _shows_failure(line: str) -> bool:
    if line.startswith("Error:") or any(phrase in line for phrase in _PHRASES):
        return True
    return any(int(m.group(1)) > 0 for pattern in _COUNTS for m in pattern.finditer(line))


def failure_line(command: str, output: str) -> str | None:
    """The first output line that shows a failure, when the command's status hid it; otherwise None."""
    main = _main_command(command)
    if not main or _is_plugin(main) or not status_masked(command):
        return None
    for line in _ANSI.sub("", str(output)[-OUTPUT_LIMIT:]).splitlines():
        if _shows_failure(line):
            return line
    return None


def tool_output(tool_response) -> str:
    """A Bash call's stdout and stderr as one text."""
    if isinstance(tool_response, str):
        return tool_response
    if not isinstance(tool_response, dict):
        return ""
    parts = [tool_response.get(key) for key in ("stdout", "stderr")]
    return "\n".join(p for p in parts if isinstance(p, str))


def hidden_failure(event: dict) -> str | None:
    """For a PostToolUse event of a Bash call: the line that shows the failure its status hid, or None."""
    tool_input, response = event.get("tool_input"), event.get("tool_response")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if event.get("tool_name") != "Bash" or not isinstance(command, str):
        return None
    if isinstance(response, dict) and response.get("interrupted") is True:
        return None
    return failure_line(command, tool_output(response))
