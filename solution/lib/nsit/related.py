"""Command words: is a command the plugin's own, and is a working command a fix for a failed one?"""
from __future__ import annotations

import re
import shlex

TRIVIAL = frozenset(
    "ls cd cat echo pwd head tail grep rg find which mkdir touch cp mv rm sed awk wc sort less more "
    "file stat true false".split()
)
TRIVIAL_GIT = frozenset({"status", "log", "diff", "show"})
RUNNERS = frozenset(
    "npm pnpm yarn bun npx pnpx bunx node python python3 py uv uvx poetry pipenv sh bash zsh make run "
    "exec -m dlx".split()
)
_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def _words(command: str) -> list:
    try:
        return shlex.split(command)
    except ValueError:
        return [w.strip("'\"") for w in command.split()]


def _program(words: list) -> list:
    """The words from the program on: leading environment assignments dropped."""
    i = 0
    while i < len(words) and _ASSIGNMENT.match(words[i]):
        i += 1
    return words[i:]


def is_plugin_call(command) -> bool:
    """`nsit …`, also in the approved form `NSIT_SESSION_ID=… NSIT_PROJECT_DIR=… '/…/bin/nsit' …`."""
    if not isinstance(command, str):
        return False
    try:
        words = _program(shlex.split(command))
    except ValueError:
        return False
    return bool(words) and words[0].rstrip("/").rsplit("/", 1)[-1] == "nsit"


def normalise(command: str) -> str:
    return " ".join(str(command).split())


def _is_project_command(words: list) -> bool:
    if not words:
        return False
    first = words[0]
    if first in TRIVIAL:
        return False
    if first == "git" and len(words) > 1 and words[1] in TRIVIAL_GIT:
        return False
    return True


def _significant(words: list) -> set:
    tokens = set()
    for word in words:
        if word.startswith("-"):
            continue
        if "/" in word:
            word = word.rstrip("/").rsplit("/", 1)[-1]
        if word and word not in RUNNERS:
            tokens.add(word)
    return tokens


def related(failed: str, worked: str) -> bool:
    """True when `worked` looks like the fixed form of `failed`: both project commands, not the same
    command, sharing a significant token."""
    if is_plugin_call(failed) or is_plugin_call(worked):
        return False
    if normalise(failed) == normalise(worked):
        return False
    a, b = _program(_words(failed)), _program(_words(worked))
    if not (_is_project_command(a) and _is_project_command(b)):
        return False
    return bool(_significant(a) & _significant(b))
