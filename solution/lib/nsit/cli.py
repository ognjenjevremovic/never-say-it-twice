"""The `nsit` command line: subcommands come from the registry."""
from __future__ import annotations

import argparse
import sys

from . import registry
from .paths import cli_project


class UsageError(Exception):
    """Exit 2 with this message."""


class Refused(Exception):
    """Exit 3 with this message: what to do next."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(f"{self.prog}: {message}")


def build_parser() -> Parser:
    parser = Parser(prog="nsit", add_help=False,
                    description="never-say-it-twice: project memory for Claude Code.")
    sub = parser.add_subparsers(dest="command", parser_class=Parser)
    for name, cmd in registry.commands().items():
        p = sub.add_parser(name, help=cmd.summary, description=cmd.summary, add_help=False)
        cmd.configure(p)
    return parser


def _option_words(action) -> str:
    if not action.option_strings:
        return action.metavar or action.dest.upper()
    flag = max(action.option_strings, key=len)
    if action.nargs == 0:
        return flag
    return f"{flag} {action.metavar or action.dest.upper()}"


def help_text() -> str:
    """Every subcommand and option, one line each, built from the registered parsers."""
    parser = build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    rows = []
    for name, cmd in registry.commands().items():
        p = sub.choices[name]
        actions = [a for a in p._actions if a.help != argparse.SUPPRESS]
        usage = " ".join(
            [f"nsit {name}"]
            + [_option_words(a) for a in actions if not a.option_strings]
            + [_option_words(a) if a.required else f"[{_option_words(a)}]"
               for a in actions if a.option_strings]
        )
        rows.append((usage, cmd.summary))
        rows.extend((f"  {_option_words(a)}", a.help or "") for a in actions)
    width = max(len(u) for u, _ in rows if len(u) <= 30) + 2
    lines = ["never-say-it-twice keeps this project's decisions and lessons. Commands:", ""]
    for usage, summary in rows:
        if len(usage) >= width:
            lines.append(f"{usage}  {summary}")
        else:
            lines.append(f"{usage.ljust(width)}{summary}")
    return "\n".join(lines)


def run(argv: list) -> int:
    parser = build_parser()
    try:
        if not argv:
            raise UsageError("nsit: a subcommand is needed (see `nsit help`)")
        args = parser.parse_args(argv)
        return registry.commands()[args.command].run(args, cli_project())
    except Refused as exc:
        print(str(exc))
        return 3
    except UsageError as exc:
        print(str(exc), file=sys.stderr)
        print("See `nsit help`.", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"nsit: {exc}", file=sys.stderr)
        return 1


def required_text(value: str, what: str) -> str:
    value = (value or "").strip()
    if not value:
        raise UsageError(f"nsit: {what} must not be empty")
    return value
