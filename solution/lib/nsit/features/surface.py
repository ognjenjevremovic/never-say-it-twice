"""Surface scoped rules once per session, before the action they are about.

A reminder after a tool ran comes too late, so the first matching Bash command, or the first write
into a scoped folder whose rules Claude Code has not loaded yet, is denied once with the rules as the
reason; Claude repeats it knowing them. A Read loads the folder's rule file, so it counts as surfaced.
Surfaced rule ids live in the session state.
"""
from __future__ import annotations

import os
import re

from .. import globs, guard, ledger, render, state
from ..registry import on
from . import expiry
from .scope import scope_of

WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")

AGAIN = "If the command already follows it, run it again unchanged."


def _search(pattern: str, text: str) -> bool:
    try:
        return re.search(pattern, text) is not None
    except re.error:  # a hand-edited ledger; `nsit` itself rejects bad patterns
        return False


def _in_folders(rel: str, patterns: list) -> bool:
    try:
        return globs.matches(rel, patterns)
    except ValueError:  # a hand-edited ledger; `nsit` itself rejects bad globs
        return False


def _surface_once(ctx, rules: list) -> list:
    """The rules not yet surfaced in this session, now marked surfaced."""
    return mark_surfaced(ctx.project, ctx.session_id, rules)


def mark_surfaced(project, session_id, rules: list) -> list:
    """Mark rules surfaced in the session; returns those that were not yet.

    Recording commands call it too: a rule Claude just recorded, learned or updated is one it knows.
    """
    fresh = []

    def change(data):
        seen = list(data.get("surfaced") or [])
        for rule in rules:
            if rule["id"] not in seen:
                seen.append(rule["id"])
                fresh.append(rule)
        data["surfaced"] = seen

    if rules:
        state.update(project, session_id, change)
    return fresh


def _gate(ctx, heading: str, matching: list):
    """Deny once with the matching rules not yet surfaced. A rule whose end condition is met now is
    ended instead, and Claude is told."""
    rules, ended = expiry.unended(ctx.project, matching)
    answer = {"context": "\n".join(ended)} if ended else {}
    fresh = _surface_once(ctx, rules)
    if fresh:
        lines = [heading] + [render.rule_line(r) for r in fresh] + [AGAIN]
        answer.update(permission="deny", reason="\n".join(lines))
    return answer or None


def command_gate(ctx):
    if ctx.event.get("tool_name") != "Bash" or not ctx.session_id:
        return None
    command = (ctx.event.get("tool_input") or {}).get("command")
    if not isinstance(command, str) or guard.is_own_command(command):  # nsit is never gated
        return None
    matching = [r for r in ledger.active(ledger.load(ctx.project))
                if any(_search(p, command) for p in scope_of(r, "commands"))]
    return _gate(ctx, "Project memory for this command (shown once per session):", matching)


def _under(root: str, path: str) -> str | None:
    if path == root or os.path.commonpath([root, path]) != root:
        return None
    return os.path.relpath(path, root).replace(os.sep, "/")


def project_paths(project, file_path) -> list:
    """`file_path` relative to the project root, as written and with its links resolved.

    Empty when it resolves outside the project. Claude Code's loader sees the path as written, and the
    resolved path names the same file, so a folder rule on either one applies.
    """
    if not isinstance(file_path, str) or not file_path:
        return []
    real_root = os.path.realpath(project.root)
    resolved = _under(real_root, os.path.realpath(os.path.join(real_root, file_path)))
    if resolved is None:
        return []
    found = [resolved]
    for root in (os.path.abspath(project.root), real_root):
        written = _under(root, os.path.normpath(os.path.join(root, file_path)))
        if written and written not in found:
            found.append(written)
    return found


def _folder_rules(ctx) -> list:
    tool_input = ctx.event.get("tool_input") or {}
    rels = project_paths(ctx.project, tool_input.get("file_path") or tool_input.get("notebook_path"))
    return [r for r in ledger.active(ledger.load(ctx.project)) if rels
            and any(_in_folders(rel, scope_of(r, "paths")) for rel in rels)]


def folder_gate(ctx):
    if ctx.event.get("tool_name") not in WRITE_TOOLS or not ctx.session_id:
        return None
    return _gate(ctx, "Project memory for this folder (shown once per session):", _folder_rules(ctx))


def mark_read(ctx):
    if ctx.event.get("tool_name") == "Read" and ctx.session_id:
        _surface_once(ctx, _folder_rules(ctx))
    return None


def _mentions(prompt: str, phrase: str) -> bool:
    words = r"\s+".join(re.escape(w) for w in phrase.split())
    return bool(words) and re.search(rf"(?<!\w){words}(?!\w)", prompt, re.IGNORECASE) is not None


def prompt_rules(ctx):
    prompt = ctx.event.get("prompt")
    if not isinstance(prompt, str) or not ctx.session_id:
        return None
    matching = [r for r in ledger.active(ledger.load(ctx.project))
                if any(_mentions(prompt, p) for p in scope_of(r, "prompts"))]
    fresh = _surface_once(ctx, matching)
    if not fresh:
        return None
    return {"context": "\n".join(["Project memory for this kind of task:"]
                                  + [render.rule_line(r) for r in fresh])}


def register():
    on("UserPromptSubmit", prompt_rules)
    on("PreToolUse", command_gate)
    on("PreToolUse", folder_gate)
    on("PostToolUse", mark_read)
