"""Tell Claude about stale instructions: at session start and after a change that can move code."""
from __future__ import annotations

import re
from pathlib import PurePosixPath

from .. import scanner, state
from ..registry import on

REPORT_LIMIT = 8
MOVES = re.compile(r"(?:^|[\s;&|(])(?:git[ \t]+)?(?:mv|rm)[ \t]")
FILE_TOOLS = ("Write", "Edit", "MultiEdit")
WATCHED = {"package.json", "Makefile", "makefile", "GNUmakefile", "CLAUDE.md", "CLAUDE.local.md", "AGENTS.md"}
WATCHED.update(name for names in scanner.LOCKFILES.values() for name in names)


def report(ctx):
    """New findings for this session, at most REPORT_LIMIT; the rest come with the next report."""
    reported = set(state.load(ctx.project, ctx.session_id).get("stale_reported") or [])
    new = [f for f in scanner.scan(ctx.project) if scanner.fingerprint(f) not in reported]
    if not new:
        return None
    shown = new[:REPORT_LIMIT]
    prints = {scanner.fingerprint(f) for f in shown}
    state.update(ctx.project, ctx.session_id, lambda data: data.update(
        stale_reported=sorted(set(data.get("stale_reported") or []) | prints)))
    lines = ["Instructions that look stale:"] + [scanner.describe(f) for f in shown]
    if len(new) > len(shown):
        lines.append(f"({len(new) - len(shown)} more: run nsit check)")
    return {"context": "\n".join(lines)}


def _moves_code(ctx) -> bool:
    tool = ctx.event.get("tool_name")
    tool_input = ctx.event.get("tool_input")
    if not isinstance(tool_input, dict):
        return False
    if tool == "Bash":
        command = tool_input.get("command")
        return isinstance(command, str) and bool(MOVES.search(command))
    path = tool_input.get("file_path")
    if tool not in FILE_TOOLS or not isinstance(path, str) or not path:
        return False
    rel = PurePosixPath(ctx.project.rel(path) if path.startswith("/") else path)
    return rel.name in WATCHED or (rel.parts[:2] == (".claude", "rules") and rel.suffix == ".md")


def after_change(ctx):
    return report(ctx) if _moves_code(ctx) else None


def register():
    on("SessionStart", report, order=95)
    on("PostToolUse", after_change, order=60)
