"""`nsit retire` and `nsit update`: end or change a rule by hand; the history keeps what it was."""
from __future__ import annotations

import copy
import json

from .. import cli, ledger, render
from ..persist import redact_all
from ..redact import redact
from ..registry import command
from .expiry import end
from . import surface
from .remember import add_rule_arguments, apply_rule_options, session_id

TRACKED = ("text", "why", "by", "source", "scope", "until", "enforce")


def _rule_or_exit(data: dict, name: str, rule_id: str) -> dict:
    rule = ledger.find(data, rule_id)
    if rule is None:
        raise cli.UsageError(f"nsit {name}: no rule {rule_id} (see `nsit list --all`)")
    return rule


def _report(project, verb: str, rule: dict) -> None:
    target = render.file_for(project, rule) if rule.get("status") == "active" else None
    where = f" in {project.rel(target)}" if target else ""
    print(f"{verb} {rule['id']}{where}:")
    print(render.rule_line(rule))


def configure_retire(parser) -> None:
    parser.add_argument("id", metavar="ID", help="the rule to end, such as r4")
    parser.add_argument("--why", required=True, metavar="REASON", help="why it no longer holds")


def run_retire(args, project) -> int:
    why = ledger.cap(redact(cli.required_text(args.why, "--why")), ledger.WHY_LIMIT)
    with ledger.transaction(project) as data:
        rule = _rule_or_exit(data, "retire", args.id)
        if rule.get("status") != "active":
            raise cli.UsageError(f"nsit retire: {args.id} is already {rule.get('status')}")
        end(rule, f"retired: {why}", "retired", detail=why)
        retired = copy.deepcopy(rule)
    _report(project, "Retired", retired)
    print("It stays in the ledger with its history; `nsit show " + args.id + "` has the record.")
    return 0


def configure_update(parser) -> None:
    parser.add_argument("id", metavar="ID", help="the rule to change, such as r4")
    parser.add_argument("--text", metavar="RULE", help="the rule, as one sentence")
    parser.add_argument("--why", metavar="REASON", help="the reason given, or 'reason not given'")
    add_rule_arguments(parser, recording=False)


TEXT_FIELDS = (("text", ledger.TEXT_LIMIT), ("why", ledger.WHY_LIMIT), ("by", ledger.BY_LIMIT))


def _apply(rule: dict, args) -> bool:
    """Apply the given options. Text is redacted before it is capped, so no secret is cut in half.

    Returns whether redaction changed anything.
    """
    redacted = False
    for field, limit in TEXT_FIELDS:
        value = getattr(args, field)
        if value is not None:
            value = cli.required_text(value, f"--{field}")
            clean = redact(value)
            redacted = redacted or clean != value
            rule[field] = ledger.cap(clean, limit)
    if args.quote is not None:
        clean = redact(args.quote)
        redacted = redacted or clean != args.quote
        rule["source"] = dict(rule.get("source") or {}, quote=ledger.cap(clean, ledger.TEXT_LIMIT))
    apply_rule_options(rule, args)
    saved = redact_all(rule)
    redacted = redacted or saved != rule
    rule.clear()
    rule.update(saved)
    return redacted


def run_update(args, project) -> int:
    given = [k for k, v in vars(args).items() if k not in ("command", "id") and v is not None]
    if not given:
        raise cli.UsageError("nsit update: nothing to change; give --text, --why or another option")
    with ledger.transaction(project) as data:
        rule = _rule_or_exit(data, "update", args.id)
        changed = copy.deepcopy(rule)
        redacted = _apply(changed, args)
        fields = [k for k in TRACKED if changed.get(k) != rule.get(k)]
        if fields:
            detail = "; ".join(f"{k} was {json.dumps(rule.get(k), ensure_ascii=False)}" for k in fields)
            rule.clear()
            rule.update(changed)
            ledger.history(rule, "updated", detail)
        updated = copy.deepcopy(rule)
    if not fields:
        print(f"{args.id} is unchanged: it already says that.")
        return 0
    if updated.get("status") == "active":
        surface.mark_surfaced(project, session_id(), [updated])
    _report(project, "Updated", updated)
    if redacted:
        print("Something that looked like a secret was replaced with [redacted] before saving; "
              "secrets are never kept.")
    return 0


def register():
    command("retire", "end a rule by hand; it keeps its history", configure_retire, run_retire)
    command("update", "change a rule's text, reason or options; the history keeps the old values",
            configure_update, run_update)
