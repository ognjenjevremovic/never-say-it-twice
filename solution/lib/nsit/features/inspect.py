"""`nsit list`, `nsit show` and `nsit help`: look at the memory."""
from __future__ import annotations

import json

from .. import cli, ledger, render
from ..registry import command


def run_list(args, project) -> int:
    data = ledger.load(project)
    rules = data["rules"] if args.all else ledger.active(data)
    if not rules:
        print("No rules kept yet." if not data["rules"] else "No active rules; `nsit list --all` shows ended ones.")
        return 0
    for rule in rules:
        line = render.rule_line(rule)
        status = rule.get("status", "active")
        print(line if status == "active" else f"{line} ({status})")
    return 0


def run_show(args, project) -> int:
    rule = ledger.find(ledger.load(project), args.id)
    if rule is None:
        raise cli.UsageError(f"nsit show: no rule {args.id} (see `nsit list --all`)")
    print(json.dumps(rule, indent=2, ensure_ascii=False))
    return 0


def run_help(args, project) -> int:
    print(cli.help_text())
    return 0


def register():
    command("list", "the active rules, one line each", lambda p: p.add_argument(
        "--all", action="store_true", help="also ended and replaced rules"), run_list)
    command("show", "the full record of one rule", lambda p: p.add_argument(
        "id", metavar="ID", help="a rule id such as r1"), run_show)
    command("help", "every subcommand and option, one line each", lambda p: None, run_help)
