"""Keep the instructions clean: a new rule never duplicates or contradicts what is already kept.

A near-duplicate of an active rule with the same scope confirms that rule instead of adding one.
"""
from __future__ import annotations

from .. import ledger, similarity
from ..redact import redact
from ..registry import rule_check


def _scope_key(rule: dict) -> tuple:
    scope = rule.get("scope") or {}
    return tuple(tuple(sorted(str(v) for v in scope.get(k) or [])) for k in ("paths", "commands", "prompts"))


def _confirm(existing: dict, rule: dict) -> None:
    quote = (rule.get("source") or {}).get("quote")
    detail = f"confirmed by {rule.get('by')}" + (f': "{quote}"' if quote else "")
    ledger.history(existing, "confirmed", redact(detail))


def check(project, data: dict, rule: dict, args):
    others = [r for r in ledger.active(data) if r is not rule]
    same = next((r for r in others if _scope_key(r) == _scope_key(rule)
                 and similarity.duplicate(r.get("text", ""), rule["text"])), None)
    if same is not None:
        data["rules"][:] = [r for r in data["rules"] if r is not rule]
        _confirm(same, rule)
        return [f"Already kept as {same['id']}; confirmed again."]
    return None


def register():
    rule_check(check)
