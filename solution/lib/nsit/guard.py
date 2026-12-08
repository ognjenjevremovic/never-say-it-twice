"""Command guard: is a Bash command a safe, plugin-owned `nsit` call?"""
from __future__ import annotations

import re
import shlex
from pathlib import Path

# The plugin's own wrapper. Approved calls run it by absolute path, never whatever `nsit` is on PATH.
OWN_BINARY = str(Path(__file__).resolve().parent.parent.parent / "bin" / "nsit")

# The durable CLI contract (PRD). `hook` is left out on purpose: only Claude Code runs hooks.
SUBCOMMANDS = frozenset(
    {"remember", "learn", "retire", "update", "list", "show", "check", "help"}
)

# Subcommands that change the memory: running one counts as recording.
RECORDING = frozenset({"remember", "learn", "update", "retire"})

_START = re.compile(r"nsit[ \t]+([a-z]+)(?=[ \t]|$)")
_OUTSIDE_FORBIDDEN = set(";&|<>\n`$")
_DOUBLE_FORBIDDEN = set("`$\n")


def _quoting_is_safe(command: str) -> bool:
    """No chaining, piping, redirection, substitution or newline outside single quotes."""
    i, n = 0, len(command)
    quote = None
    while i < n:
        c = command[i]
        if quote == "'":
            if c == "'":
                quote = None
        elif quote == '"':
            if c in _DOUBLE_FORBIDDEN:
                return False
            if c == "\\":
                i += 1  # the escaped character is literal (and checked above when it is ` or $)
                if i < n and command[i] in _DOUBLE_FORBIDDEN:
                    return False
            elif c == '"':
                quote = None
        else:
            if c in _OUTSIDE_FORBIDDEN:
                return False
            if c == "\\":
                i += 1  # an escaped character is literal, but a line continuation is not allowed
                if i < n and command[i] == "\n":
                    return False
            elif c in ("'", '"'):
                quote = c
        i += 1
    return quote is None


def is_own_command(command: str) -> bool:
    if not isinstance(command, str):
        return False
    stripped = command.lstrip(" \t")
    match = _START.match(stripped)
    if not match or match.group(1) not in SUBCOMMANDS:
        return False
    return _quoting_is_safe(stripped)


def with_context(command: str, session_id: str | None, root: str) -> str:
    """Prefix the session id and project root, which the Bash tool does not pass on.

    Call only for a command `is_own_command` accepted.
    """
    rest = command.lstrip(" \t")[len("nsit"):]
    return (
        f"NSIT_SESSION_ID={shlex.quote(session_id or '')} NSIT_PROJECT_DIR={shlex.quote(root)} "
        f"{shlex.quote(OWN_BINARY)}{rest}"
    )


def rewritten_subcommand(command) -> str | None:
    """The subcommand of a command this guard rewrote (session id, project root, the plugin's own
    binary, a known subcommand, nothing chained), or None for anything else."""
    if not isinstance(command, str) or not command.startswith("NSIT_SESSION_ID="):
        return None  # before anything slower: shlex is quadratic on a very long word
    if not _quoting_is_safe(command):
        return None
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    if (len(words) >= 4 and words[0].startswith("NSIT_SESSION_ID=")
            and words[1].startswith("NSIT_PROJECT_DIR=") and words[2] == OWN_BINARY
            and words[3] in SUBCOMMANDS):
        return words[3]
    return None


def recorded_subcommand(command) -> str | None:
    """The recording subcommand of a command this guard rewrote, or None for anything else."""
    sub = rewritten_subcommand(command)
    return sub if sub in RECORDING else None
