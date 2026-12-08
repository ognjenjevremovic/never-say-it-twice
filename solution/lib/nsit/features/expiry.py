"""Rules that end by themselves: `--until`, ending met rules at session start and every prompt."""
from __future__ import annotations

import argparse

from .. import conditions, ledger, persist
from ..paths import cli_project
from ..redact import redact
from ..registry import on, rule_option, rule_sentence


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


def with_conditions(data: dict) -> list:
    return [r for r in ledger.active(data) if isinstance(r.get("until"), dict)]


def condition_report(project) -> list:
    """One line per active rule with an end condition: `<id> <text>: met (<evidence>)` or `: not met`."""
    lines = []
    for rule in with_conditions(ledger.load(project)):
        until = rule["until"]
        if until.get("kind") == "manual":
            result = "manual, end it with nsit retire"
        else:
            evidence = conditions.check(project, rule)
            result = f"met ({evidence})" if evidence else "not met"
        lines.append(f"{rule['id']} {until.get('text')}: {result}")
    return lines


def end(rule: dict, reason: str, event: str, detail: str | None = None) -> None:
    """Mark a rule ended with its reason; the ledger keeps it and its history."""
    reason = redact(reason)
    now = persist.utc_now()
    rule["status"] = "ended"
    rule["ended"] = {"at": now, "reason": reason}
    ledger.history(rule, event, redact(detail) if detail is not None else reason, at=now)


def notice(rule: dict, reason: str) -> str:
    return f"Rule {rule['id']} ended: {rule['until']['text']} ({reason}). It no longer applies."


def end_met(project, rules: list) -> list:
    """End every given rule whose condition is met (the transaction re-renders). Returns the notices."""
    met = [(rule["id"], evidence) for rule in rules
           for evidence in [conditions.check(project, rule)] if evidence]
    if not met:
        return []
    notices = []
    with ledger.transaction(project) as data:
        for rule_id, evidence in met:
            rule = ledger.find(data, rule_id)
            if rule and rule.get("status") == "active":
                end(rule, evidence, "ended")
                notices.append(notice(rule, rule["ended"]["reason"]))
    return notices


def end_if_met(project, rule: dict):
    """Re-check one rule now and end it when its condition is met.

    The public single-rule check: enforcement calls it before it blocks. Returns the notice
    (`Rule r4 ended: … It no longer applies.`) when the rule ended, or None when it still applies.
    """
    notices = end_met(project, [rule]) if rule.get("status") == "active" else []
    return notices[0] if notices else None


def expire(ctx):
    notices = end_met(ctx.project, with_conditions(ledger.load(ctx.project)))
    return {"context": "\n".join(notices)} if notices else None


PROTOCOL = ("A rule that holds for a while takes --until '<condition>' (merged:<branch>, tag:<glob>, "
            "date:YYYY-MM-DD, more in nsit help) and ends by itself; nsit update <id> changes a rule.")


def register():
    on("SessionStart", lambda ctx: {"context": PROTOCOL}, order=92)
    on("SessionStart", expire, order=5)
    on("UserPromptSubmit", expire, order=5)
    rule_option("--until", "end the rule by itself: merged:<branch>, tag:<glob>, version:>=x.y.z, "
                "date:YYYY-MM-DD, exists:<path>, gone:<path>, commit:<text>, or words",
                _apply_until, metavar="CONDITION", type=_until_type)
    rule_sentence(ends_sentence)
