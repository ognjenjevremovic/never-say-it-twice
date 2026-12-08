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
    lines, repo = [], conditions.Repo(project)
    for rule in with_conditions(ledger.load(project)):
        until = rule["until"]
        if until.get("kind") == "manual":
            result = "manual, end it with nsit retire"
        else:
            evidence, note = conditions.evaluate(project, rule, repo)
            result = (f"met ({evidence})" if evidence else "not met") + (f"; {note}" if note else "")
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


def _end_met(project, rules: list) -> dict:
    """End every given rule whose condition is met (the transaction re-renders): `{id: notice}`."""
    repo = conditions.Repo(project)
    met = [(rule["id"], evidence) for rule in rules if isinstance(rule.get("until"), dict)
           for evidence in [conditions.check(project, rule, repo)] if evidence]
    if not met:
        return {}
    notices = {}
    with ledger.transaction(project) as data:
        for rule_id, evidence in met:
            rule = ledger.find(data, rule_id)
            if rule and rule.get("status") == "active":
                end(rule, evidence, "ended")
                notices[rule_id] = notice(rule, rule["ended"]["reason"])
    return notices


def end_met(project, rules: list) -> list:
    """End every given rule whose condition is met. Returns the notices."""
    return list(_end_met(project, rules).values())


def unended(project, rules: list) -> tuple:
    """Re-check the given rules now, before a feature acts on them: `(rules still in force, notices)`.

    A rule whose condition was met since the last prompt is ended here, so it never blocks or surfaces
    after its end; the notice tells Claude in the same answer.
    """
    ended = _end_met(project, rules)
    return [r for r in rules if r.get("id") not in ended], list(ended.values())


def expire(ctx):
    notices = end_met(ctx.project, with_conditions(ledger.load(ctx.project)))
    return {"context": "\n".join(notices)} if notices else None


def register():
    on("SessionStart", expire, order=5)
    on("UserPromptSubmit", expire, order=5)
    rule_option("--until", "end the rule by itself: merged:<branch>, tag:<glob>, version:>=x.y.z, "
                "date:YYYY-MM-DD, exists:<path>, gone:<path>, commit:<text>, or words",
                _apply_until, metavar="CONDITION", type=_until_type)
    rule_sentence(ends_sentence)
