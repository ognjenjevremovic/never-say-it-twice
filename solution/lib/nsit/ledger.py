"""The ledger store: the only reader-writer of `.claude/never-say-it-twice/memory.json`."""
from __future__ import annotations

import fcntl
import json
from contextlib import contextmanager

from . import persist
from .redact import redact
from .paths import Project

VERSION = 1
TEXT_LIMIT = 300
WHY_LIMIT = 300
BY_LIMIT = 80


class LedgerError(Exception):
    pass


def empty() -> dict:
    return {"version": VERSION, "rules": [], "failures": []}


def load(project: Project) -> dict:
    try:
        raw = project.ledger.read_text(encoding="utf-8")
    except FileNotFoundError:
        return empty()
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        raise LedgerError(f"{project.rel(project.ledger)} is not a never-say-it-twice ledger")
    data.setdefault("version", VERSION)
    data.setdefault("failures", [])
    return data


@contextmanager
def transaction(project: Project):
    """Load the ledger under an exclusive lock and yield it; save it atomically if it changed.

    The rule files are rebuilt before the lock is released, so they always match the saved ledger.
    """
    from . import render

    state = persist.ensure_state(project)
    with open(state / "memory.lock", "a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            data = load(project)
            before = json.dumps(data, sort_keys=True)
            yield data
            if json.dumps(data, sort_keys=True) != before:
                persist.write_json(project, project.ledger, data)
            render.render(project, persist.redact_all(data))
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def next_id(data: dict) -> str:
    """One more than the highest id ever given: rules are never deleted, so ids are never reused."""
    numbers = [0]
    for rule in data.get("rules", []):
        rid = str(rule.get("id", ""))
        if rid.startswith("r") and rid[1:].isdigit():
            numbers.append(int(rid[1:]))
    return f"r{max(numbers) + 1}"


def cap(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def history(rule: dict, event: str, detail: str = "", at: str | None = None) -> None:
    rule.setdefault("history", []).append({"at": at or persist.utc_now(), "event": event, "detail": detail})


def new_rule(data: dict, kind: str, text: str, why: str, by: str, source: dict) -> dict:
    """Append a new active rule with every schema field and return it.

    Text and why are redacted before they are capped, so a cap never cuts a secret in half.
    """
    now = persist.utc_now()
    rule = {
        "id": next_id(data),
        "kind": kind,
        "text": cap(redact(text), TEXT_LIMIT),
        "why": cap(redact(why), WHY_LIMIT),
        "by": cap(redact(by), BY_LIMIT),
        "created": now,
        "source": source,
        "scope": {"paths": [], "commands": [], "prompts": []},
        "until": None,
        "enforce": {"block_commands": [], "block_paths": [], "detect_commands": [],
                    "mode": "remind", "breaks": 0},
        "status": "active",
        "ended": None,
        "replaces": None,
        "replaced_by": None,
        "history": [],
    }
    history(rule, "created", f"{kind} recorded by {by}", at=now)
    data["rules"].append(rule)
    return rule


def find(data: dict, rule_id: str) -> dict | None:
    for rule in data.get("rules", []):
        if rule.get("id") == rule_id:
            return rule
    return None


def active(data: dict) -> list:
    return [r for r in data.get("rules", []) if r.get("status") == "active"]
