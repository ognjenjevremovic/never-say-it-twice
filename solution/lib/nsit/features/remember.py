"""`nsit remember`: keep a decision with who, when, why and where it came from."""
from __future__ import annotations

import os
import subprocess

from .. import ledger, render, state
from ..persist import redact_all
from ..cli import required_text
from ..registry import command, rule_options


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


def add_rule_arguments(parser) -> None:
    """The options every rule-writing command shares: --by, --quote and those features register."""
    parser.add_argument("--by", metavar="WHO", help="who said or agreed it (default: git user.name)")
    parser.add_argument("--quote", metavar="WORDS", help="the person's own words")
    for flag, help_text, _apply, kwargs in rule_options():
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
    with ledger.transaction(project) as data:
        rule = ledger.new_rule(data, kind, clean["text"], clean["why"], clean["by"], source)
        apply_rule_options(rule, args)
        saved = redact_all(rule)
        redacted = redacted or saved != rule
        rule.clear()
        rule.update(saved)
    render.render(project, ledger.load(project))
    target = render.file_for(project, saved)
    where = project.rel(target) if target else project.rel(project.ledger)
    print(f"Kept {saved['id']} in {where}:")
    print(render.rule_line(saved))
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
