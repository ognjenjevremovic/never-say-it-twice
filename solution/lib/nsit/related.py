"""Command words: is a command the plugin's own, and is a working command a fix for a failed one?"""
from __future__ import annotations

import functools
import re
import shlex

from . import guard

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
_OPERATOR_CHARS = set(";&|<>()")
_FALLBACK_TOKENS = re.compile(r"[;&|<>()]+|[^\s;&|<>()]+")


# shlex is quadratic on a long word: only the start of a very long command is read.
TOKENS_LIMIT = 20_000


def _tokens(command: str) -> list:
    """Words and shell operators (`&&`, `|`, `2>&1` as `2`, `>&`, `1`), quotes removed."""
    return list(_split(command[:TOKENS_LIMIT]))


@functools.lru_cache(maxsize=32)
def _split(command: str) -> tuple:
    """One hook asks about the same command once per lesson: split it once."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        return tuple(lexer)
    except ValueError:
        return tuple(t.strip("'\"") for t in _FALLBACK_TOKENS.findall(command))


def _is_operator(token: str) -> bool:
    return bool(token) and set(token) <= _OPERATOR_CHARS


def simple_commands(command: str, keep_assignments: bool = False) -> list:
    """The simple commands of a command line, split on `&&`, `||`, `;`, `|` and `&`, each without its
    redirections (`> out.log`, `2>&1`, `<<EOF`) and, unless asked, leading environment assignments."""
    commands, words = [], []
    tokens = _tokens(str(command))
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if _is_operator(token) and ("<" in token or ">" in token):
            if words and words[-1].isdigit() and len(words) > 1:
                words.pop()  # the file descriptor of `2>`
            i += 2  # the redirection and its target
            continue
        if _is_operator(token):
            commands.append(words if keep_assignments else _program(words))
            words = []
        else:
            words.append(token)
        i += 1
    commands.append(words if keep_assignments else _program(words))
    return [c for c in commands if c]


def _program(words: list) -> list:
    """The words from the program on: leading environment assignments dropped."""
    i = 0
    while i < len(words) and _ASSIGNMENT.match(words[i]):
        i += 1
    return words[i:]


def is_plugin_call(command) -> bool:
    """The plugin's own command on its own: `nsit …` as the guard approves it, or the approved form
    `NSIT_SESSION_ID=… NSIT_PROJECT_DIR=… '/…/bin/nsit' …`. A chained command is never one."""
    return guard.is_own_command(command) or guard.rewritten_subcommand(command) is not None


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


def _main_command(command: str) -> list:
    """The first simple command that does project work, so `cd app && pnpm test 2>&1 | tail` is
    `pnpm test`; empty when there is none."""
    return next((words for words in simple_commands(command) if _is_project_command(words)), [])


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


def command_tokens(command: str) -> set:
    """The significant tokens of a command's main simple command."""
    return _significant(_main_command(command))


_PROSE_WORD = re.compile(r"[\w.:@+/-]+")


def shared_words(command: str, text: str) -> int:
    """How many significant tokens of `command` appear as words in `text`, ignoring case."""
    words = set()
    for word in _PROSE_WORD.findall(str(text)):
        word = word.strip(".:,-").rstrip("/").rsplit("/", 1)[-1].lower()
        if word:
            words.add(word)
    return len({t.lower() for t in command_tokens(command)} & words)


_SCRIPT_VARIANT = re.compile(r"^([A-Za-z0-9_-]+):[A-Za-z0-9_:.-]+$")


def _with_script_names(tokens: set) -> set:
    """Each token, and for a package script `name:variant` also `name`."""
    found = set(tokens)
    for token in tokens:
        match = _SCRIPT_VARIANT.match(token)
        if match:
            found.add(match.group(1))
    return found


def related(failed: str, worked: str) -> bool:
    """True when `worked` looks like the fixed form of `failed`: both run project commands, they are not
    the same command, and their main simple commands share a significant token (a script `name:variant`
    shares `name`). When either has no significant token (`node --test`), the main commands must be the
    same once leading environment assignments are dropped, flags kept: `TZ=UTC node --test`."""
    if is_plugin_call(failed) or is_plugin_call(worked):
        return False
    if normalise(failed) == normalise(worked):
        return False
    failed_tokens, worked_tokens = command_tokens(failed), command_tokens(worked)
    if not failed_tokens or not worked_tokens:
        main = _main_command(failed)
        return bool(main) and main == _main_command(worked)
    return bool(_with_script_names(failed_tokens) & _with_script_names(worked_tokens))


_FILLER = frozenset({"run", "exec", "dlx", "-m", "--"})


def _main_with_assignments(command: str) -> list:
    return next((words for words in simple_commands(command, keep_assignments=True)
                 if _is_project_command(_program(words))), [])


def follows_fix(failed: str, fixed: str, command: str) -> bool:
    """Does `command` already do what `fixed` changed about `failed`? It carries every word the fix's main
    command added (`TZ=UTC`, `test:ci`; filler like `run` aside), or, when the fix added none, contains
    the whole fix."""
    before = set(_tokens(str(failed)))
    added = [w for w in _main_with_assignments(str(fixed)) if w not in before and w not in _FILLER]
    if added:
        words = set(_tokens(str(command)))
        return all(w in words for w in added)
    return bool(normalise(fixed)) and normalise(fixed) in normalise(command)


def names_a_new_word(failed: str, command: str, text: str) -> bool:
    """Does `text` (a lesson) name a word of `command` that `failed` lacks (`test:ci`, `TZ=UTC`)? Flags,
    runner words and filler aside. Then the command is what the lesson recommends."""
    before = set(_tokens(str(failed)))
    new = {w.lower() for w in _tokens(str(command)) if w not in before and not _is_operator(w)
           and not w.startswith("-") and w not in RUNNERS and w not in _FILLER}
    return bool(new & _text_words(str(text)))


_EDGE = ".,;:!?()[]{}\"'`"


def _text_words(text: str) -> set:
    """The words of a lesson's text, lower case, with the punctuation around them dropped (`test:ci.`)."""
    return {w.strip(_EDGE).lower() for w in text.split()} - {""}
