"""Rules that end by themselves: `--until`, ending met rules at session start and every prompt."""
from __future__ import annotations

import argparse

from .. import conditions
from ..paths import cli_project
from ..registry import rule_option, rule_sentence


def _until_type(text: str) -> dict:
    try:
        return conditions.parse(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc))


def _apply_until(rule: dict, until: dict) -> None:
    # Options are applied inside the CLI run, whose project is `cli_project()` too.
    rule["until"] = conditions.baseline(cli_project(), until)


def ends_sentence(rule: dict):
    until = rule.get("until")
    return f"Ends: {until['text']}." if isinstance(until, dict) and until.get("text") else None


def register():
    rule_option("--until", "end the rule by itself: merged:<branch>, tag:<glob>, version:>=x.y.z, "
                "date:YYYY-MM-DD, exists:<path>, gone:<path>, commit:<text>, or words",
                _apply_until, metavar="CONDITION", type=_until_type)
    rule_sentence(ends_sentence)
