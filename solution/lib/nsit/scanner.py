"""The staleness scanner: instruction lines that no longer match the project.

A check is a function `check(scan) -> [finding]`, added with `add_check`; a finding is
`{"file", "line", "problem", "suggestion"}` with `file` relative to the project root. `Scan` holds what
checks read: the instruction files and their lines, the ledger, and project facts (scripts, lockfiles,
`make` targets, the file list), each read once and only when a check asks. Deterministic; nothing here writes.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from pathlib import Path

from . import ledger
from .paths import RULE_FILE, Project

SKIP_DIRS = {".git", "node_modules", "vendor", "dist", "build", ".venv", "venv", "target"}
ROOT_FILES = ("CLAUDE.md", "CLAUDE.local.md", ".claude/CLAUDE.md", "AGENTS.md")
NESTED_DEPTH = 4
MAX_FILE_BYTES = 512 * 1024
MAX_WALK = 50000
OWN_RULES = (RULE_FILE.as_posix(), RULE_FILE.with_suffix("").as_posix() + "/")

LOCKFILES = {
    "npm": ("package-lock.json", "npm-shrinkwrap.json"),
    "pnpm": ("pnpm-lock.yaml",),
    "yarn": ("yarn.lock",),
    "bun": ("bun.lock", "bun.lockb"),
}
BUILTINS = set(
    "install i ci add remove rm update up exec dlx x create init publish version outdated audit link "
    "why list ls info view pack prune rebuild".split()
)  # `start` and `test` are left out: without a script they fail, so they are reported
MAKEFILES = ("GNUmakefile", "makefile", "Makefile")

CHECKS: list = []


def add_check(check):
    """Add `check(scan) -> [finding]` to every scan. Returns it, so it can be used as a decorator."""
    CHECKS.append(check)
    return check


def finding(file: str, line: int, problem: str, suggestion: str) -> dict:
    return {"file": file, "line": line, "problem": problem, "suggestion": suggestion}


def fingerprint(f: dict) -> str:
    """Stable across line moves; short enough that redaction never takes it for a token."""
    return hashlib.sha256(f"{f['file']}\0{f['problem']}".encode("utf-8")).hexdigest()[:16]


def _printable(text) -> str:
    """Escape control and format characters: findings quote file text, which reaches a terminal and Claude."""
    return "".join(c if unicodedata.category(c) not in ("Cc", "Cf") else f"\\x{ord(c):02x}"
                   for c in str(text))


def describe(f: dict) -> str:
    return _printable(f"- {f['file']}:{f['line']}: {f['problem']}. {f['suggestion']}.")


class InstructionFile:
    def __init__(self, rel: str, path: Path, lines: list):
        self.rel = rel
        self.path = path
        self.lines = lines

    def ticked(self):
        """`(line number, text)` of every back-ticked span outside fenced code."""
        for number, line, fenced in self._walk():
            if not fenced:
                for m in re.finditer(r"`([^`]+)`", line):
                    yield number, m.group(1)

    def code(self):
        """`(line number, text)` of every back-ticked span and every fenced code line."""
        for number, line, fenced in self._walk():
            if fenced:
                yield number, line
            else:
                for m in re.finditer(r"`([^`]+)`", line):
                    yield number, m.group(1)

    def _walk(self):
        fence = None
        for number, line in enumerate(self.lines, 1):
            marker = re.match(r"^\s*(```|~~~)", line)
            if marker:
                fence = None if fence == marker.group(1) else (fence or marker.group(1))
                continue
            yield number, line, fence is not None


def _read(path: Path):
    try:
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None


def _walk(root: Path, max_depth: int | None = None):
    """Relative posix paths of files under root, skipping SKIP_DIRS, in a stable order."""
    count = 0
    for folder, dirs, files in os.walk(str(root)):
        rel = Path(folder).relative_to(root)
        depth = len(rel.parts)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS
                         and (max_depth is None or depth < max_depth))
        for name in sorted(files):
            count += 1
            if count > MAX_WALK:
                return
            yield (rel / name).as_posix()


def instruction_files(project: Project) -> list:
    root = project.root
    rels = [r for r in ROOT_FILES]
    rels += [p for p in _walk(root, NESTED_DEPTH)
             if p.endswith("/CLAUDE.md") and p not in ROOT_FILES]
    rules = root / ".claude" / "rules"
    if rules.is_dir():
        rels += [f".claude/rules/{p}" for p in _walk(rules) if p.endswith(".md")]
    found, seen = [], set()
    for rel in rels:
        if rel in seen or rel.startswith(OWN_RULES[1]) or rel == OWN_RULES[0]:
            continue
        seen.add(rel)
        lines = _read(root / rel)
        if lines is not None:
            found.append(InstructionFile(rel, root / rel, lines))
    return found


class Scan:
    def __init__(self, project: Project, data: dict | None = None):
        self.project = project
        self.data = data if data is not None else ledger.load(project)
        self.files = instruction_files(project)
        self._cache: dict = {}

    def _once(self, key, compute):
        if key not in self._cache:
            self._cache[key] = compute()
        return self._cache[key]

    @property
    def scripts(self):
        """package.json script names, or None without a package.json."""
        def read():
            try:
                data = json.loads((self.project.root / "package.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
            scripts = data.get("scripts") if isinstance(data, dict) else None
            return sorted(scripts) if isinstance(scripts, dict) else []
        return self._once("scripts", read)

    @property
    def lock_owners(self) -> dict:
        """`{manager: lockfile}` for each lockfile at the project root."""
        def read():
            owners = {}
            for manager, names in LOCKFILES.items():
                for name in names:
                    if (self.project.root / name).is_file():
                        owners.setdefault(manager, name)
            return owners
        return self._once("locks", read)

    @property
    def make_targets(self):
        """`(targets, pattern rules)` of the Makefile, or None without one."""
        def read():
            for name in MAKEFILES:
                lines = _read(self.project.root / name)
                if lines is not None:
                    return _make_targets(lines)
            return None
        return self._once("make", read)

    @property
    def all_files(self) -> list:
        return self._once("files", lambda: list(_walk(self.project.root)))


def _make_targets(lines: list):
    targets, patterns = set(), []
    for line in lines:
        if line.startswith(("\t", "#")) or not line.strip():
            continue
        m = re.match(r"^([^:=#]+?)\s*::?(?!=)", line)
        if not m:
            continue
        for name in m.group(1).split():
            if name.count("%") == 1:
                patterns.append(tuple(name.split("%")))
            elif "%" in name:
                continue
            elif not name.startswith(".") and "$" not in name:
                targets.add(name)
    return targets, patterns


def scan(project: Project, data: dict | None = None) -> list:
    """Every finding of every check, ordered by file and line, without repeats."""
    context = Scan(project, data)
    out, seen = [], set()
    for check in CHECKS:
        for f in check(context) or []:
            key = (f["file"], f["line"], f["problem"])
            if key not in seen:
                seen.add(key)
                out.append(f)
    return sorted(out, key=lambda f: (f["file"], f["line"]))


# The built-in checks.

_URL = re.compile(r"^[a-z][a-z0-9+.-]*://|^www\.", re.I)
_NOT_PATH = re.compile(r"[\s*?\[\]<>{}$]")


def _path_token(token: str):
    token = re.sub(r":\d+(?::\d+)?$", "", token.strip())
    if not token or _NOT_PATH.search(token) or _URL.search(token):
        return None
    if token.startswith(("@", "~", "-", "/")):
        return None  # a scoped package, a home or absolute path, a flag: not a project path
    return token if "/" in token or token.startswith("./") else None


@add_check
def missing_paths(scan: Scan) -> list:
    out = []
    for f in scan.files:
        for number, token in f.ticked():
            path = _path_token(token)
            if path and not (scan.project.root / path).exists() and not (f.path.parent / path).exists():
                out.append(finding(f.rel, number, f"`{path}` does not exist", "Fix the path or remove it"))
    return out


_PM_COMMAND = re.compile(r"(?<![\w./-])(npm|pnpm|yarn|bun)[ \t]+(?:(run)[ \t]+)?([A-Za-z0-9][\w:.-]*)")


def _choices(kind: str, names) -> str:
    names = sorted(names)
    listed = ", ".join(names[:8]) + (", …" if len(names) > 8 else "")
    return f"Use one of its {kind} ({listed}) or remove the command" if names else "Remove the command"


@add_check
def missing_scripts(scan: Scan) -> list:
    scripts = scan.scripts
    if scripts is None:
        return []
    out = []
    for f in scan.files:
        for number, code in f.code():
            for m in _PM_COMMAND.finditer(code):
                manager, run, name = m.groups()
                if name in scripts or (not run and name in BUILTINS):
                    continue
                out.append(finding(f.rel, number, f"`{m.group(0)}`: package.json has no script `{name}`",
                                   _choices("scripts", scripts)))
    return out


@add_check
def other_package_manager(scan: Scan) -> list:
    owners = scan.lock_owners
    if len(owners) != 1:
        return []
    (owner, lockfile), = owners.items()
    out = []
    for f in scan.files:
        for number, code in f.code():
            for m in _PM_COMMAND.finditer(code):
                if m.group(1) != owner:
                    rest = m.group(0)[len(m.group(1)):]
                    out.append(finding(
                        f.rel, number,
                        f"`{m.group(0)}`: this project uses {owner} ({lockfile} is its only lockfile)",
                        f"Use `{owner}{rest}`"))
    return out


_MAKE = re.compile(r"(?<![\w./-])make[ \t]+([A-Za-z0-9_][\w.\-/]*)")


@add_check
def missing_make_targets(scan: Scan) -> list:
    make = scan.make_targets
    if make is None:
        return []
    targets, patterns = make
    out = []
    for f in scan.files:
        for number, code in f.code():
            for m in _MAKE.finditer(code):
                name = m.group(1)
                if name in targets or any(len(name) > len(pre) + len(suf) and name.startswith(pre)
                                          and name.endswith(suf) for pre, suf in patterns):
                    continue
                out.append(finding(f.rel, number, f"`{m.group(0)}`: the Makefile has no target `{name}`",
                                   _choices("targets", targets)))
    return out


def _glob_regex(glob: str) -> str:
    glob = re.sub(r"\*{3,}", "**", glob)
    out, i = [], 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif glob.startswith("**", i):
            out.append(".*")
            i += 2
        elif glob[i] == "*":
            out.append("[^/]*")
            i += 1
        elif glob[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(glob[i]))
            i += 1
    return "".join(out)


def _local_matches(path: str, globs) -> bool:
    """A small stand-in for `nsit.globs.matches`: `*`, `?`, `**`, a trailing `/`, and no-`/` at any depth."""
    for glob in globs:
        glob = glob.strip().lstrip("/")
        if glob.endswith("/"):
            glob += "**"
        pattern = _glob_regex(glob)
        if "/" not in glob:
            pattern = "(?:.*/)?" + pattern
        if re.fullmatch(pattern, path):
            return True
    return False


try:
    from .globs import matches as _matches
except ImportError:  # the shared matcher comes with the scope feature
    _matches = _local_matches


def _rule_location(scan: Scan, rule: dict):
    from . import render

    target = render.file_for(scan.project, rule)
    path = target or scan.project.ledger
    marker = f"[{rule['id']}]" if target else f'"id": "{rule["id"]}"'
    for number, line in enumerate(_read(path) or [], 1):
        if marker in line:
            return scan.project.rel(path), number
    return scan.project.rel(path), 1


@add_check
def rules_matching_no_file(scan: Scan) -> list:
    out = []
    for rule in ledger.active(scan.data):
        globs = [g for g in ((rule.get("scope") or {}).get("paths") or []) if isinstance(g, str)]
        if not globs:
            continue
        try:
            if any(_matches(path, globs) for path in scan.all_files):
                continue
        except (ValueError, re.error):
            continue  # a hand-edited glob that does not parse is the scope feature's to report
        file, line = _rule_location(scan, rule)
        listed = ", ".join(f"`{g}`" for g in globs)
        out.append(finding(
            file, line, f"rule {rule['id']} applies to {listed}, which match no file",
            f"Move it with `nsit update {rule['id']} --paths '<glob>'` or end it with "
            f"`nsit retire {rule['id']} --why '<reason>'`"))
    return out
