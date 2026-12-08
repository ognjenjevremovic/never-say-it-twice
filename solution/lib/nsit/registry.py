"""Where features plug in.

Each module in `nsit.features` defines `register()`, which calls `on(...)` for hook events,
`command(...)` for CLI subcommands, `rule_option(...)` / `rule_words(...)` / `rule_sentence(...)` to extend
rules, `rule_files(...)` to render rules into files of their own and `rule_check(...)` to vet a new rule.
Shared files stay unchanged when a feature is added: a new module is enough.
"""
from __future__ import annotations

import importlib
import pkgutil
from typing import Callable

# Hook event names as `nsit hook <event>` takes them, mapped to Claude Code's names.
EVENTS = {
    "session-start": "SessionStart",
    "user-prompt-submit": "UserPromptSubmit",
    "pre-tool-use": "PreToolUse",
    "post-tool-use": "PostToolUse",
    "post-tool-use-failure": "PostToolUseFailure",
    "stop": "Stop",
}

_handlers: dict = {name: [] for name in EVENTS.values()}
_commands: dict = {}
_rule_options: list = []
_rule_words: list = []
_rule_sentences: list = []
_rule_files: list = []
_rule_checks: list = []
_loaded = False


def on(event: str, handler: Callable, order: int = 50) -> None:
    """Call `handler(ctx)` for a Claude Code event; it returns a contribution dict or None."""
    _handlers[event].append((order, len(_handlers[event]), handler))


def handlers(event: str) -> list:
    load_features()
    return [h for _, _, h in sorted(_handlers.get(event, []), key=lambda t: (t[0], t[1]))]


class Command:
    def __init__(self, name: str, summary: str, configure: Callable, run: Callable,
                 approvable: bool = True):
        self.name = name
        self.summary = summary
        self.configure = configure
        self.run = run
        self.approvable = approvable


def command(name: str, summary: str, configure: Callable, run: Callable,
            approvable: bool = True) -> None:
    """A CLI subcommand. `configure(parser)` adds arguments; `run(args, project)` returns the exit code."""
    _commands[name] = Command(name, summary, configure, run, approvable)


def commands() -> dict:
    load_features()
    return dict(sorted(_commands.items()))


def rule_option(flag: str, help: str, apply: Callable, **argparse_kwargs) -> None:
    """An option of `remember`-like commands. `apply(rule, value)` stores it on the rule."""
    _rule_options.append((flag, help, apply, argparse_kwargs))


def rule_options() -> list:
    load_features()
    return list(_rule_options)


def rule_words(describe: Callable) -> None:
    """`describe(rule)` returns extra words for the rendered line's parenthesis, or None."""
    _rule_words.append(describe)


def rule_word_functions() -> list:
    load_features()
    return list(_rule_words)


def rule_sentence(describe: Callable) -> None:
    """`describe(rule)` returns a sentence for the rendered line, placed after the reason, or None."""
    _rule_sentences.append(describe)


def rule_sentence_functions() -> list:
    load_features()
    return list(_rule_sentences)


def rule_files(render: Callable, locate: Callable) -> None:
    """Rules kept in files of a feature's own.

    `render(project, data)` rewrites them and returns the files changed; `locate(project, rule)` returns
    the file a rule renders into, or None when it is not one of the feature's rules.
    """
    _rule_files.append((render, locate))


def rule_file_functions() -> list:
    load_features()
    return list(_rule_files)


def rule_check(check: Callable, *options: tuple, order: int = 50) -> None:
    """Vet every new rule in the record step `remember` and `learn` share, inside the ledger transaction.

    `check(project, data, rule, args)` runs after `rule` is built and added to `data`. It may change `data`,
    raise `cli.UsageError` (exit 2) or `cli.Refused` (exit 3) to store nothing, and returns lines to print
    or None; when it takes `rule` back out of `data["rules"]`, no rule is added. `options` are
    `(flag, help, argparse kwargs)` that only recording commands take. Checks run by `order`.
    """
    _rule_checks.append((order, len(_rule_checks), check, options))


def rule_check_functions() -> list:
    """`(check, options)` pairs in the order they run."""
    load_features()
    return [(c, o) for _, _, c, o in sorted(_rule_checks, key=lambda t: (t[0], t[1]))]


def load_features() -> None:
    global _loaded
    if _loaded:
        return
    _loaded = True
    from . import features

    for info in sorted(pkgutil.iter_modules(features.__path__), key=lambda m: m.name):
        module = importlib.import_module(f"{features.__name__}.{info.name}")
        register = getattr(module, "register", None)
        if register:
            register()
