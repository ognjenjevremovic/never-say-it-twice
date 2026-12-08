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

from . import globs, ledger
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
# Subcommands of npm, pnpm, yarn and bun other than running a script. `start` and `test` are left out:
# without a script npm fails on them, so they are reported.
BUILTINS = set(
    "install i in ci add remove rm r uninstall un unlink update up upgrade exec dlx x create init publish "
    "unpublish version outdated audit link ln why list ls la ll info view show pack prune rebuild dedupe "
    "config c get set cache login logout adduser whoami store workspace workspaces env setup root bin help "
    "doctor fund owner access token search star stars deprecate dist-tag explore fix import patch "
    "patch-commit licenses node plugin global self-update import constraints npm pm repl completion "
    "query sbom ping prefix edit docs home bugs repo hook org team profile restart stop".split()
)
# Subcommands that touch a project's dependencies or run its scripts: wrong with another manager's lockfile.
PROJECT_COMMANDS = set("install i in ci add remove rm r uninstall un update up upgrade run run-script "
                       "test t start".split())
SOURCE_FILE = re.compile(r"\.(?:[cm]?[jt]sx?|json|sh)$")
NEGATION = re.compile(r"\b(?:never|not|don't|dont|do not|instead of|avoid|no longer|rather than|without)\b",
                      re.I)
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
        """`(line number, text)` of every back-ticked span and every fenced code line but comments."""
        for number, line, fenced in self._walk():
            if fenced:
                if not line.lstrip().startswith(("#", "//")):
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
    """The file's lines, broken only at `\r\n`, `\r` and `\n` (as `bytes.splitlines` does), so a form feed
    or a Unicode line separator never shifts a line number."""
    try:
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            return None
        lines = re.split(r"\r\n|\r|\n", path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return None
    if lines[-1] == "":
        lines.pop()
    return lines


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
    def workspaces(self) -> bool:
        """A monorepo: scripts may live in its packages, so the root scripts do not tell."""
        def read():
            if (self.project.root / "pnpm-workspace.yaml").is_file():
                return True
            try:
                data = json.loads((self.project.root / "package.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return False
            return isinstance(data, dict) and bool(data.get("workspaces"))
        return self._once("workspaces", read)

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


def _stale_path(root: Path, folder: Path, path: str) -> bool:
    """Missing under a folder that exists: a moved or deleted file, not a MIME type, branch or import.

    A `./name.ext` token has no folder to anchor it, so its extension is taken as the sign of a file.
    """
    parts = [p for p in path.split("/") if p not in ("", ".")]
    for base in (root, folder):
        if (base / path).exists():
            return False
    if len(parts) > 1:
        return any((base / parts[0]).is_dir() for base in (root, folder))
    return path.startswith("./") and bool(re.search(r"\.\w+$", path))


@add_check
def missing_paths(scan: Scan) -> list:
    out = []
    for f in scan.files:
        for number, token in f.ticked():
            path = _path_token(token)
            if path and _stale_path(scan.project.root, f.path.parent, path):
                out.append(finding(f.rel, number, f"`{path}` does not exist", "Fix the path or remove it"))
    return out


_PM_COMMAND = re.compile(r"(?<![\w./-])(npm|pnpm|yarn|bun)[ \t]+(?:(run|run-script)[ \t]+)?([^\s;&|()'\"`,]+)")
_SCRIPT_NAME = re.compile(r"^[A-Za-z0-9][\w:.-]*$")


class PMCommand:
    def __init__(self, m, rest: str):
        self.manager, self.run, self.name = m.groups()
        self.text = m.group(0)
        self.rest = rest

    def runs_project(self, scripts) -> bool:
        """Does it install into the project or run one of its scripts?"""
        if self.run:
            return True
        if self.manager == "bun" and self.name in ("test", "build"):
            return False  # bun's own test runner and bundler
        return self.name in PROJECT_COMMANDS or self.name in scripts


def _pm_commands(f: InstructionFile):
    """`(line number, command)` for each plain package-manager command a reader would run.

    Left out, because whether they are right cannot be told from the project: commands on a line that
    says not to run them, global installs, flags before the name, and files or paths given to run.
    """
    for number, code in f.code():
        if NEGATION.search(f.lines[number - 1]):
            continue
        for m in _PM_COMMAND.finditer(code):
            name = m.group(3)
            rest = code[m.end():].split(";")[0].split("&&")[0].split("|")[0]
            if (not _SCRIPT_NAME.match(name) or SOURCE_FILE.search(name)
                    or re.search(r"(?:^|\s)(?:-g|--global)(?:\s|$)", rest)):
                continue
            yield number, PMCommand(m, rest)


def _choices(kind: str, names) -> str:
    names = sorted(names)
    listed = ", ".join(names[:8]) + (", …" if len(names) > 8 else "")
    return f"Use one of its {kind} ({listed}) or remove the command" if names else "Remove the command"


def _server_js(scan: Scan) -> bool:
    return (scan.project.root / "server.js").is_file()


@add_check
def missing_scripts(scan: Scan) -> list:
    """npm runs only scripts and its own commands, and `pnpm run` only scripts; pnpm, yarn and bun
    also run installed binaries and files by name, so those are not checked."""
    scripts = scan.scripts
    if scripts is None or scan.workspaces:
        return []
    out = []
    for f in scan.files:
        for number, cmd in _pm_commands(f):
            if not (cmd.manager == "npm" or (cmd.manager == "pnpm" and cmd.run)):
                continue
            if cmd.name in scripts or (not cmd.run and cmd.name in BUILTINS):
                continue
            if cmd.name == "start" and not cmd.run and _server_js(scan):
                continue  # npm start falls back to `node server.js`
            out.append(finding(f.rel, number, f"`{cmd.text}`: package.json has no script `{cmd.name}`",
                               _choices("scripts", scripts)))
    return out


@add_check
def other_package_manager(scan: Scan) -> list:
    owners = scan.lock_owners
    if len(owners) != 1:
        return []
    (owner, lockfile), = owners.items()
    scripts = scan.scripts or []
    out = []
    for f in scan.files:
        for number, cmd in _pm_commands(f):
            if cmd.manager == owner or not cmd.runs_project(scripts):
                continue
            out.append(finding(
                f.rel, number, f"`{cmd.text}`: this project uses {owner} ({lockfile} is its only lockfile)",
                f"Write it with {owner}, or remove it if it no longer applies"))
    return out


_MAKE = re.compile(r"(?<![\w./-])make[ \t]+([^;&|()`]+)")


def _make_targets_named(words: str):
    """The targets of `make …`, or None when a flag makes them uncertain (`-C dir`, `-f file`)."""
    targets = []
    for word in words.split():
        if word.startswith("-"):
            return None
        if "=" in word:
            continue  # a variable: `make DEBUG=1 build`
        if not re.match(r"^[A-Za-z0-9_][\w.\-/]*$", word):
            break
        targets.append(word)
    return targets


@add_check
def missing_make_targets(scan: Scan) -> list:
    make = scan.make_targets
    if make is None:
        return []
    targets, patterns = make
    out = []
    for f in scan.files:
        for number, code in f.code():
            if NEGATION.search(f.lines[number - 1]):
                continue
            for m in _MAKE.finditer(code):
                for name in _make_targets_named(m.group(1)) or []:
                    if name in targets or any(len(name) > len(pre) + len(suf) and name.startswith(pre)
                                              and name.endswith(suf) for pre, suf in patterns):
                        continue
                    out.append(finding(f.rel, number, f"`make {name}`: the Makefile has no target `{name}`",
                                       _choices("targets", targets)))
    return out


def _rule_location(scan: Scan, rule: dict):
    from . import render

    target = render.file_for(scan.project, rule)
    path = target or scan.project.ledger
    marker = f"[{rule['id']}]" if target else f'"id": "{rule["id"]}"'
    for number, line in enumerate(_read(path) or [], 1):
        if marker in line:
            return scan.project.rel(path), number
    return scan.project.rel(path), 1


def _in_skipped_folder(glob: str) -> bool:
    glob = glob[2:] if glob.startswith("./") else glob
    return glob.split("/", 1)[0] in SKIP_DIRS


@add_check
def rules_matching_no_file(scan: Scan) -> list:
    """Folder rules whose globs match no file. Rules for folders the walk skips (vendor, dist, …) are
    left out, and so is everything when the walk stops at its cap before it could tell."""
    pending = {}
    for rule in ledger.active(scan.data):
        patterns = [g for g in ((rule.get("scope") or {}).get("paths") or []) if isinstance(g, str)]
        if patterns and not all(_in_skipped_folder(g) for g in patterns):
            pending[rule["id"]] = (rule, patterns)
    count = 0
    for path in _walk(scan.project.root) if pending else ():
        count += 1
        for rule_id, (_rule, patterns) in list(pending.items()):
            try:
                if globs.matches(path, patterns):
                    del pending[rule_id]
            except (ValueError, re.error):
                del pending[rule_id]  # a hand-edited glob that does not parse is the scope feature's to report
        if not pending:
            break
    if count >= MAX_WALK:
        return []
    out = []
    for rule, patterns in pending.values():
        file, line = _rule_location(scan, rule)
        listed = ", ".join(f"`{g}`" for g in patterns)
        out.append(finding(
            file, line, f"rule {rule['id']} applies to {listed}, which match no file",
            f"Move it with `nsit update {rule['id']} --paths '<glob>'` or end it with "
            f"`nsit retire {rule['id']} --why '<reason>'`"))
    return out
