"""The `nsit` command line: subcommands come from the registry."""
from __future__ import annotations

import argparse
import sys

from . import registry
from .paths import cli_project


class UsageError(Exception):
    """Exit 2 with this message."""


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


def run(argv: list) -> int:
    parser = build_parser()
    try:
        if not argv:
            raise UsageError("nsit: a subcommand is needed (see `nsit help`)")
        args = parser.parse_args(argv)
        return registry.commands()[args.command].run(args, cli_project())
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
