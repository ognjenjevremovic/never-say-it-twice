"""Scope: a rule applies only in some folders (`--paths`), before some commands (`--when-command`)
or for some kinds of task (`--when-prompt`).

Folder rules render into `.claude/rules/never-say-it-twice/<slug>.md` with `paths:` frontmatter, which
Claude Code loads only in those folders. Command and task rules live in the ledger only.
"""
from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path

from .. import globs, persist, render
from ..paths import RULE_FILE, Project
from ..registry import rule_files, rule_option, rule_sentence

SCOPE_DIR = RULE_FILE.with_suffix("")
SLUG_LIMIT = 48


def _globs_type(text: str) -> list:
    try:
        return globs.parse(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc))


def _paths(rule: dict) -> list:
    return list((rule.get("scope") or {}).get("paths") or [])


def _key(paths: list) -> tuple:
    return tuple(sorted(set(paths)))


def slug(paths) -> str:
    key = _key(paths)
    base = re.sub(r"[^a-z0-9]+", "-", " ".join(key).lower()).strip("-")
    base = base[:SLUG_LIMIT].rstrip("-") or "files"
    digest = hashlib.sha256("\n".join(key).encode("utf-8")).hexdigest()[:6]
    return f"{base}-{digest}"


def _folder_file(project: Project, paths) -> Path:
    return project.root / SCOPE_DIR / f"{slug(paths)}.md"


def _yaml_string(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def folder_file_text(key: tuple, rules: list) -> str:
    return "\n".join(
        ["---", "paths:"] + [f"  - {_yaml_string(g)}" for g in key] + ["---", "", render.HEADER, "",
         f"# Project memory for {', '.join(key)}", ""]
        + [render.rule_line(r) for r in rules]
    ) + "\n"


def render_folder_files(project: Project, data: dict) -> list:
    groups: dict = {}
    for rule in data.get("rules", []):
        if rule.get("status") == "active" and _paths(rule):
            groups.setdefault(_key(_paths(rule)), []).append(rule)
    changed, wanted = [], set()
    for key, rules in groups.items():
        path = _folder_file(project, key)
        wanted.add(path.name)
        if persist.write_text(project, path, folder_file_text(key, rules)):
            changed.append(path)
    folder = project.root / SCOPE_DIR
    if folder.is_dir():
        for path in sorted(folder.glob("*.md")):
            if path.name not in wanted and persist.remove(project, path):
                changed.append(path)
        try:
            folder.rmdir()
        except OSError:
            pass  # not empty
    return changed


def locate(project: Project, rule: dict):
    return _folder_file(project, _paths(rule)) if _paths(rule) else None


def describe(rule: dict) -> str | None:
    paths = _paths(rule)
    return f"Applies to: {', '.join(paths)}." if paths else None


def _set_paths(rule: dict, value: list) -> None:
    rule["scope"]["paths"] = value


def register():
    rule_option("--paths", "only in these folders: 'glob[,glob…]', relative to the project root",
                _set_paths, metavar="GLOBS", type=_globs_type)
    rule_sentence(describe)
    rule_files(render_folder_files, locate)
