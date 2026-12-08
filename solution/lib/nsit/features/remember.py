"""`nsit remember`: keep a decision with who, when, why and where it came from."""
from __future__ import annotations

import copy
import os
import subprocess

from .. import ledger, render, state
from ..persist import redact_all
from ..cli import required_text
from ..registry import command, rule_check_functions, rule_options
from . import surface


def git_user(project) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(project.root), "config", "user.name"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    name = out.stdout.strip()
    return name if out.returncode == 0 and name else None


def session_id() -> str | None:
    return os.environ.get("NSIT_SESSION_ID") or None


BY_HELP = "who said or agreed it (default: git user.name)"


def add_rule_arguments(parser, recording: bool = True, by_help: str = BY_HELP) -> None:
    """The options every rule-writing command shares: --by, --quote and those features register.

    Recording commands (`remember`, `learn`) also take the options of the checks a new rule passes.
    """
    parser.add_argument("--by", metavar="WHO", help=by_help)
    parser.add_argument("--quote", metavar="WORDS", help="the person's own words")
    for flag, help_text, _apply, kwargs in rule_options():
        parser.add_argument(flag, help=help_text, **kwargs)
    if recording:
        for _check, options in rule_check_functions():
            for flag, help_text, kwargs in options:
                parser.add_argument(flag, help=help_text, **kwargs)


def apply_rule_options(rule: dict, args) -> None:
    for flag, _help, apply, kwargs in rule_options():
        value = getattr(args, kwargs.get("dest") or flag.lstrip("-").replace("-", "_"), None)
        if value is not None:
            apply(rule, value)


def configure(parser) -> None:
    parser.add_argument("text", metavar="RULE", help="the rule, as one sentence")
    parser.add_argument("--why", required=True, metavar="REASON",
                        help="the reason given, or 'reason not given'")
    add_rule_arguments(parser)


def keep(project, kind: str, args, source: dict) -> int:
    """Store a rule. Every input is redacted before it is capped, so no secret is cut in half."""
    given = {
        "text": required_text(args.text, "the rule text"),
        "why": required_text(args.why, "--why"),
        "by": (args.by or "").strip() or git_user(project) or "the person",
        "source": source,
    }
    clean = redact_all(given)
    redacted = clean != given
    source = dict(clean["source"])
    if source.get("quote"):
        source["quote"] = ledger.cap(source["quote"], ledger.TEXT_LIMIT)
    notes = []
    with ledger.transaction(project) as data:
        before = {r.get("id"): copy.deepcopy(r) for r in data["rules"]}
        rule = ledger.new_rule(data, kind, clean["text"], clean["why"], clean["by"], source)
        apply_rule_options(rule, args)
        saved = redact_all(rule)
        redacted = redacted or saved != rule
        rule.clear()
        rule.update(saved)
        for check, _options in rule_check_functions():
            notes += check(project, data, rule, args) or []
            if not any(r is rule for r in data["rules"]):
                break
        added = any(r is rule for r in data["rules"])
        touched = [copy.deepcopy(r) for r in ledger.active(data) if before.get(r.get("id")) != r]
    surface.mark_surfaced(project, source.get("session"), touched)
    if added:
        target = render.file_for(project, rule)
        where = project.rel(target) if target else project.rel(project.ledger)
        print(f"Kept {rule['id']} in {where}:")
        print(render.rule_line(rule))
    for note in notes:
        print(note)
    if redacted:
        print("Something that looked like a secret was replaced with [redacted] before saving; "
              "secrets are never kept.")
    return 0


def run(args, project) -> int:
    sid = session_id()
    quote = (args.quote or "").strip() or state.load(project, sid).get("prompt") or None
    return keep(project, "decision", args, {"type": "chat", "session": sid, "quote": quote})


def register():
    command("remember", "keep a decision, preference, convention, name or correction", configure, run)
