"""`nsit hook <event>`: run every registered handler and merge their answers into one."""
from __future__ import annotations

import json
import sys

from . import registry
from .paths import Project, hook_project
from .persist import log_error


class HookContext:
    def __init__(self, name: str, event: dict, project: Project):
        self.name = name  # Claude Code's event name, e.g. "PreToolUse"
        self.event = event
        self.project = project

    @property
    def session_id(self):
        sid = self.event.get("session_id")
        return sid if isinstance(sid, str) and sid else None


def merge(name: str, parts: list) -> dict | None:
    """Merge handler contributions.

    A contribution may hold: "context" (additionalContext), "system_message", and for
    PreToolUse "permission" ("allow" or "deny") with "reason" and "updated_input", and "final"
    on a deny that must stand alone (a block: other denies' reasons are dropped);
    for Stop "block" (a reason).
    """
    parts = [p for p in parts if p]
    if not parts:
        return None
    out: dict = {}
    specific: dict = {}
    context = [p["context"] for p in parts if p.get("context")]
    messages = [p["system_message"] for p in parts if p.get("system_message")]
    if name == "PreToolUse":
        denies = [p for p in parts if p.get("permission") == "deny"]
        allows = [p for p in parts if p.get("permission") == "allow"]
        chosen = [p for p in denies if p.get("final")] or denies or allows
        if chosen:
            specific["permissionDecision"] = "deny" if denies else "allow"
            reasons = [p["reason"] for p in chosen if p.get("reason")]
            if reasons:
                specific["permissionDecisionReason"] = "\n\n".join(reasons)
            if not denies:
                updated = [p["updated_input"] for p in allows if p.get("updated_input")]
                if updated:
                    specific["updatedInput"] = updated[0]
    if name == "Stop":
        blocks = [p["block"] for p in parts if p.get("block")]
        if blocks:
            out["decision"] = "block"
            out["reason"] = "\n\n".join(blocks)
    if context and name != "Stop":
        specific["additionalContext"] = "\n\n".join(context)
    if specific:
        out["hookSpecificOutput"] = {"hookEventName": name, **specific}
    if messages:
        out["systemMessage"] = "\n".join(messages)
    return out or None


def _call(handler, ctx: HookContext, event_arg: str):
    """One feature's failure is logged and skipped; the other features still answer."""
    try:
        return handler(ctx)
    except Exception as exc:
        feature = getattr(handler, "__module__", "?").rsplit(".", 1)[-1]
        log_error(ctx.project, f"hook {event_arg} feature {feature}", exc)
        return None


def run(event_arg: str, stdin) -> int:
    """Always returns 0. A failing feature is skipped; an unreadable event answers nothing."""
    event: dict = {}
    project = hook_project(None)
    try:
        raw = stdin.read()
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        event = json.loads(raw) if raw.strip() else {}
        if not isinstance(event, dict):
            raise ValueError("event is not a JSON object")
        project = hook_project(event)
        name = registry.EVENTS.get(event_arg)
        if name is None:
            raise ValueError(f"unknown hook event {event_arg!r}")
        ctx = HookContext(name, event, project)
        answer = merge(name, [_call(handler, ctx, event_arg) for handler in registry.handlers(name)])
        if answer:
            sys.stdout.write(json.dumps(answer, ensure_ascii=False) + "\n")
    except Exception as exc:  # the hook must never fail the session
        log_error(project, f"hook {event_arg}", exc)
    return 0
