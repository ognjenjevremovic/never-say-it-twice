"""Keep the instructions clean: a new rule never duplicates or contradicts what is already kept.

A near-duplicate of an active rule with the same scope confirms that rule instead of adding one. A rule
related to an active one is refused until it says `--replaces <id>` (the old rule ends, linked both ways)
or `--force-new`.
"""
from __future__ import annotations

from .. import cli, ledger, render, similarity
from ..redact import redact
from ..registry import rule_check, rule_words

RELATED_RULES = "Refused: the new rule touches what these active rules say:"
RULES_ADVICE = "Run again with --replaces <id> if the new rule changes it, or --force-new if both should stay."


def _scope_key(rule: dict) -> tuple:
    scope = rule.get("scope") or {}
    return tuple(tuple(sorted(str(v) for v in scope.get(k) or [])) for k in ("paths", "commands", "prompts"))


def _confirm(existing: dict, rule: dict) -> None:
    quote = (rule.get("source") or {}).get("quote")
    detail = f"confirmed by {rule.get('by')}" + (f': "{quote}"' if quote else "")
    ledger.history(existing, "confirmed", redact(detail))


def _to_replace(data: dict, args) -> list:
    """The active rules `--replaces` names; an unknown or inactive id is a usage error."""
    found = []
    for rule_id in getattr(args, "replaces", None) or []:
        rule = ledger.find(data, rule_id)
        if rule is None:
            raise cli.UsageError(f"nsit {args.command}: no rule {rule_id} to replace (see `nsit list --all`)")
        if rule.get("status") != "active":
            raise cli.UsageError(f"nsit {args.command}: {rule_id} is {rule.get('status')}; "
                                 "only an active rule can be replaced")
        if rule not in found:
            found.append(rule)
    return found


def _replace(old: dict, new: dict) -> str:
    old["status"] = "replaced"
    old["replaced_by"] = new["id"]
    ledger.history(old, "replaced", f"replaced by {new['id']}")
    new["replaces"] = sorted(set(new.get("replaces") or []) | {old["id"]}, key=lambda i: (len(i), i))
    ledger.history(new, "replaces", f"replaces {old['id']}")
    return f"{old['id']} is replaced by {new['id']}; it leaves the rule files and keeps its history."


def check(project, data: dict, rule: dict, args):
    others = [r for r in ledger.active(data) if r is not rule]
    replaced = _to_replace(data, args)
    same = next((r for r in others if _scope_key(r) == _scope_key(rule)
                 and similarity.duplicate(r.get("text", ""), rule["text"])), None)
    if same is not None:
        data["rules"][:] = [r for r in data["rules"] if r is not rule]
        _confirm(same, rule)
        notes = [f"Already kept as {same['id']}; confirmed again."]
        return notes + [_replace(old, same) for old in replaced if old is not same]
    if not replaced and not getattr(args, "force_new", False):
        related = [r for r in others if similarity.related(r.get("text", ""), rule["text"])]
        if related:
            raise cli.Refused("\n".join([RELATED_RULES] + [render.rule_line(r) for r in related]
                                        + [RULES_ADVICE]))
    return [_replace(old, rule) for old in replaced]


def replaces_words(rule: dict):
    ids = rule.get("replaces")
    return f"replaces {', '.join(ids)}" if isinstance(ids, list) and ids else None


def register():
    rule_check(
        check,
        ("--replaces", "the rule ends the active rule ID and is linked to it (repeatable)",
         {"metavar": "ID", "action": "append"}),
        ("--force-new", "keep the rule next to the related ones it was refused for",
         {"action": "store_true"}),
    )
    rule_words(replaces_words)
