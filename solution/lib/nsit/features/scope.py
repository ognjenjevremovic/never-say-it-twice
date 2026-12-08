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

from .. import globs, patterns, persist, render
from ..paths import RULE_FILE, Project
from ..registry import on, rule_files, rule_option, rule_sentence

SCOPE_DIR = RULE_FILE.with_suffix("")
SLUG_LIMIT = 48

PROTOCOL = (
    "Scoped rules add --paths 'src/api/**' (those folders only), --when-command '\\bmigrate\\b' "
    "(before that command) or --when-prompt 'release' (next to such a task)."
)


def _usage(check, *args):
    """Run a check; its ValueError becomes argparse's usage error (exit 2, nothing stored)."""
    try:
        return check(*args)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc))


def _globs_type(text: str) -> list:
    return [_usage(patterns.check_secret_free, g) for g in _usage(globs.parse, text)]


def _regex(text: str) -> str:
    text = patterns.check_one_line(text, "a regular expression").strip()
    if not text:
        raise ValueError("the regular expression must not be empty")
    try:
        re.compile(text)
    except re.error as exc:
        raise ValueError(f"{text!r} is not a valid Python regular expression: {exc}")
    return patterns.check_secret_free(text)


def _regex_type(text: str) -> str:
    return _usage(_regex, text)


def _words(text: str) -> list:
    found = []
    for part in patterns.check_one_line(text, "--when-prompt words").split(","):
        words = " ".join(part.split())
        if words and words.lower() not in (w.lower() for w in found):
            found.append(words)
    if not found:
        raise ValueError("at least one word or phrase is needed")
    return found


def _words_type(text: str) -> list:
    return _usage(_words, text)


def scope_of(rule: dict, field: str) -> list:
    return list((rule.get("scope") or {}).get(field) or [])


def _paths(rule: dict) -> list:
    return scope_of(rule, "paths")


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
    parts = []
    if _paths(rule):
        parts.append(f"Applies to: {', '.join(_paths(rule))}.")
    if scope_of(rule, "commands"):
        parts.append("Applies before commands matching "
                     + " or ".join(f"`{c}`" for c in scope_of(rule, "commands")) + ".")
    if scope_of(rule, "prompts"):
        parts.append("Applies to tasks about: " + ", ".join(f'"{p}"' for p in scope_of(rule, "prompts")) + ".")
    return " ".join(parts) or None


def _setter(field: str):
    def apply(rule: dict, value) -> None:
        rule["scope"][field] = value if isinstance(value, list) else [value]
    return apply


def register():
    rule_option("--paths", "only in these folders: 'glob[,glob…]', relative to the project root",
                _setter("paths"), metavar="GLOBS", type=_globs_type)
    rule_option("--when-command", "surface the rule before the first matching Bash command (a Python regex)",
                _setter("commands"), metavar="REGEX", type=_regex_type)
    rule_option("--when-prompt", "surface the rule next to a prompt with these words: 'word[,word…]'",
                _setter("prompts"), metavar="WORDS", type=_words_type)
    rule_sentence(describe)
    rule_files(render_folder_files, locate)
    on("SessionStart", lambda ctx: {"context": PROTOCOL}, order=91)
