"""End conditions: parse `--until` text and check it against git and the file system.

`parse` turns the text into `{kind, value, text}`; `baseline` adds what the condition is measured
from (the `HEAD` commit, the tags that already match); `check(project, rule)` returns the evidence when
the rule's condition is met, or None. Nothing here writes.

Evidence is the short sha, the tag, the version or the condition's own value, never a commit message:
it reaches Claude's context, and a commit subject is text anyone with a pull request can write.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timezone

from .paths import Project
from .persist import log_error
from . import patterns

_BRANCH = re.compile(r"^[A-Za-z0-9_][\w./-]*$")
_TAG_GLOB = re.compile(r"^[\w.*?\[\]/-]+$")
_VERSION = re.compile(r"^(>=|<=|>|<|=)\s*(\d+(?:\.\d+){0,2})$")
_DATE = re.compile(r"^\d{4}-\d\d-\d\d$")
_NUMBERS = re.compile(r"^v?(\d+(?:\.\d+)*)")
_HEX = re.compile(r"^[0-9a-f]{4,40}$")


def _valid_date(value: str) -> bool:
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False
    return bool(_DATE.match(value))


_FORMS = {
    "merged": (lambda v: bool(_BRANCH.match(v)) and ".." not in v, "until branch `{}` is merged"),
    "tag": (lambda v: bool(_TAG_GLOB.match(v)) and not v.startswith("-"),
            "until a new tag matching `{}` is created"),
    "version": (lambda v: bool(_VERSION.match(v)), None),
    "date": (_valid_date, "until {}"),
    "exists": (lambda v: bool(v) and "\n" not in v, "until `{}` exists"),
    "gone": (lambda v: bool(v) and "\n" not in v, "until `{}` is gone"),
    "commit": (lambda v: bool(v) and "\n" not in v, 'until a commit mentions "{}"'),
}


class SecretLike(ValueError):
    pass


def parse(text: str) -> dict:
    """`{kind, value, text}`. A text that fits no form is kept as a manual condition.

    The value of a checkable form is used as is (a branch, a glob, a path), so it is never redacted:
    a value that redaction would change is refused instead.
    """
    text = " ".join(str(text).split())
    if not text:
        raise ValueError("--until must not be empty")
    kind, sep, value = text.partition(":")
    kind, value = kind.strip().lower(), value.strip()
    form = _FORMS.get(kind) if sep else None
    if form and form[0](value):
        try:
            patterns.check_secret_free(value)
        except ValueError:
            raise SecretLike(f"--until {kind}:… looks like it holds a secret; secrets are never kept")
        if kind == "version":
            op, number = _VERSION.match(value).groups()
            value = op + number
            words = f"until the project version is {op} {number}"
        else:
            words = form[1].format(value)
        return {"kind": kind, "value": value, "text": words}
    words = text if text.lower().startswith("until ") else f"until {text}"
    return {"kind": "manual", "value": text, "text": words}


def _git(project: Project, *args: str):
    """stdout of a git command in the project, or None when it fails or git is missing."""
    try:
        out = subprocess.run(["git", "-C", str(project.root), *args],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


class Repo:
    """What the checks ask git about the project as a whole, asked once per evaluation."""

    def __init__(self, project: Project):
        self.project = project
        self._cache: dict = {}

    def git(self, *args: str):
        return _git(self.project, *args)

    def _once(self, key, compute):
        if key not in self._cache:
            self._cache[key] = compute()
        return self._cache[key]

    @property
    def in_tree(self) -> bool:
        return self._once("tree", lambda: (self.git("rev-parse", "--is-inside-work-tree") or "").strip() == "true")

    @property
    def branch(self) -> str:
        return self._once("branch", lambda: (self.git("symbolic-ref", "--short", "-q", "HEAD") or "").strip())

    def has_commit(self, sha: str) -> bool:
        return self._once(("commit", sha), lambda: self.git("rev-parse", "--verify", "-q", f"{sha}^{{commit}}")
                          is not None)


_CREATED = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")


class Start:
    """Where a git condition is measured from: its baseline commit, or, when that commit is gone
    (history rewritten, a shallow clone), the rule's creation time, with a note saying so."""

    def __init__(self, repo: Repo, until: dict, created):
        self.base, self.since, self.note = until.get("baseline"), None, None
        self.known = True
        if self.base and not repo.has_commit(self.base):
            self.known = isinstance(created, str) and bool(_CREATED.match(created))
            self.note = (f"baseline commit {self.base} not found, measured from "
                         f"{created if self.known else 'an unknown time'}")
            self.base, self.since = None, created if self.known else None

    def range(self, end: str):
        """git arguments for the commits after the start up to `end`, or None when it cannot be told."""
        if not self.known:
            return None
        if self.base:
            return [f"{self.base}..{end}"]
        return [f"--since={self.since}", end] if self.since else [end]


def _matching_tags(project: Project, glob: str) -> list:
    return sorted((_git(project, "tag", "--list", glob) or "").split())


def _tag_print(tag: str) -> str:
    """A tag as stored: tag names are not secrets, but redaction would rewrite one that looks random."""
    return hashlib.sha256(tag.encode("utf-8")).hexdigest()[:16]


def baseline(project: Project, until: dict) -> dict:
    """The condition with what it is measured from: `HEAD` now and, for tags, the tags that match now.

    The commit is kept abbreviated: a full sha looks like a random token to redaction.
    """
    until = dict(until)
    if until.get("kind") in ("merged", "commit", "tag"):
        head = _git(project, "rev-parse", "--verify", "-q", "--short=12", "HEAD")
        until["baseline"] = head.strip() if head else None
    if until.get("kind") == "tag":
        until["tags"] = [_tag_print(t) for t in _matching_tags(project, until["value"])]
    if until.get("kind") == "merged":
        made_on = (_git(project, "symbolic-ref", "--short", "-q", "HEAD") or "").strip() or None
        until["made_on"] = made_on
        if made_on == until["value"] and until.get("baseline"):
            # Its commit is the branch's own work only when no other local branch has it yet.
            holders = (_git(project, "for-each-ref", "--contains", "HEAD", "--format=%(refname:short)",
                            "refs/heads") or "").split()
            until["own_tip"] = holders == [made_on]
    return until


def _merge_sources(branch: str) -> list:
    """Default merge subjects (git, GitHub, GitLab) that name `branch` as what was merged."""
    b = re.escape(branch)
    into = r"(?: into '?(?P<into>[^'\s]+)'?)?$"
    return [re.compile(p, re.I) for p in (
        rf"^merge branch '{b}'(?: of \S+)?{into}",
        rf"^merge remote-tracking branch '[^'/\s]+/{b}'{into}",
        rf"^merge pull request #\d+ from [^/\s]+/{b}(?:\s|$)",
    )]


def _merged(repo: Repo, until: dict, start: Start):
    branch = until["value"]
    if repo.branch == branch:
        return None  # on the branch itself, its own commits and merges say nothing about it being merged
    # Made on the branch, at a commit of its own: that commit reaching another line is the merge, even a
    # fast-forward with nothing committed after the rule.
    # A detached HEAD (inspecting the tip, bisect) is on no line at all, so it merges nothing.
    made_here = (until.get("made_on") == branch and until.get("own_tip") is True and bool(start.base)
                 and bool(repo.branch))
    found_ref = False
    for ref in (f"refs/heads/{branch}", f"refs/remotes/origin/{branch}"):
        tip = repo.git("rev-parse", "--verify", "-q", f"{ref}^{{commit}}")
        if not tip:
            continue
        found_ref = True
        tip = tip.strip()
        if repo.git("merge-base", "--is-ancestor", tip, "HEAD") is None:
            continue
        if made_here:
            return f"branch {branch} ({tip[:7]}) is merged into HEAD"
        span = start.range(tip)
        new = repo.git("rev-list", "--count", *span) if span else None
        if new and int(new.strip() or 0) > 0:
            return f"branch {branch} ({tip[:7]}) is merged into HEAD"
    if made_here and not found_ref and repo.git("merge-base", "--is-ancestor", start.base, "HEAD") is not None:
        return f"branch {branch} ({start.base[:7]}) is merged into HEAD"  # merged, then deleted
    span = start.range("HEAD")
    if not span:
        return None
    sources = _merge_sources(branch)
    for line in (repo.git("log", "--merges", "--format=%h%x09%s", *span) or "").splitlines():
        sha, _, subject = line.partition("\t")
        for source in sources:
            m = source.match(subject.strip())
            if m and (m.groupdict().get("into") or "").lower() != branch.lower():
                return f"merge commit {sha} names branch {branch}"
    return None


def _tag(repo: Repo, until: dict, start: Start):
    known = set(until.get("tags") or [])
    new = [t for t in _matching_tags(repo.project, until["value"])
           if t not in known and _tag_print(t) not in known]
    return f"tag {new[0][:80]} was created" if new else None


def _commit(repo: Repo, until: dict, start: Start):
    span = start.range("HEAD")
    log = (repo.git("log", "--format=%h%x00%B%x1e", *span) or "") if span else ""
    needle = until["value"].lower()
    for entry in log.split("\x1e"):
        sha, _, message = entry.strip().partition("\x00")
        if sha and needle in message.lower():
            return f'commit {sha} mentions "{until["value"]}"'
    return None


def _numbers(text: str):
    m = _NUMBERS.match(text.strip())
    if not m:
        return None
    parts = [int(p) for p in m.group(1).split(".")][:3]
    return tuple(parts + [0] * (3 - len(parts)))


def _pyproject_version(text: str):
    section = None
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        header = re.match(r"^\[([^\]]+)\]$", line)
        if header:
            section = header.group(1).strip()
            continue
        if section in ("project", "tool.poetry"):
            m = re.match(r"""^version\s*=\s*["']([^"']+)["']$""", line)
            if m:
                return m.group(1)
    return None


def project_version(project: Project):
    """`(version, file)` from package.json or pyproject.toml, or None."""
    try:
        data = json.loads((project.root / "package.json").read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("version"), str):
            return data["version"], "package.json"
    except (OSError, ValueError):
        pass
    try:
        version = _pyproject_version((project.root / "pyproject.toml").read_text(encoding="utf-8"))
        if version:
            return version, "pyproject.toml"
    except OSError:
        pass
    return None


_COMPARE = {
    ">=": lambda a, b: a >= b, ">": lambda a, b: a > b, "=": lambda a, b: a == b,
    "<=": lambda a, b: a <= b, "<": lambda a, b: a < b,
}


def _version(repo: Repo, until: dict, start: Start):
    project = repo.project
    op, wanted = _VERSION.match(until["value"]).groups()
    found = project_version(project)
    have = _numbers(found[0]) if found else None
    if have is None or not _COMPARE[op](have, _numbers(wanted)):
        return None
    return f"version {'.'.join(map(str, have))} in {found[1]}"


def _date(repo: Repo, until: dict, start: Start):
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"today is {today}" if today >= until["value"] else None


def _path(project: Project, value: str):
    """Does it exist (a dangling symlink counts)? Raises OSError when the system cannot tell."""
    try:
        os.lstat(str(project.root / value))
    except (FileNotFoundError, NotADirectoryError):
        return False
    return True


_CHECKS = {
    "merged": _merged,
    "tag": _tag,
    "commit": _commit,
    "version": _version,
    "date": _date,
    "exists": lambda r, u, s: f"`{u['value']}` exists" if _path(r.project, u["value"]) else None,
    "gone": lambda r, u, s: f"`{u['value']}` is gone" if not _path(r.project, u["value"]) else None,
}
_NEEDS_GIT = ("merged", "tag", "commit")


def evaluate(project: Project, rule: dict, repo: Repo | None = None) -> tuple:
    """`(evidence, note)`: the evidence when the rule's end condition is met, else None; and a note when
    the condition had to be measured some other way than asked (a missing baseline commit), else None.

    Outside a git repo the git conditions are not met; a manual condition never is. Pass one `repo` to
    evaluate several rules with one look at git.
    """
    until = rule.get("until") if isinstance(rule, dict) else None
    if not isinstance(until, dict):
        return None, None
    test = _CHECKS.get(until.get("kind"))
    value, base = until.get("value"), until.get("baseline")
    # The ledger can be edited by hand: what reaches git must still be a valid form and a hex commit.
    if test is None or not isinstance(value, str) or not _FORMS[until["kind"]][0](value):
        return None, None
    if base is not None and not (isinstance(base, str) and _HEX.match(base)):
        return None, None
    repo = repo or Repo(project)
    if until["kind"] in _NEEDS_GIT and not repo.in_tree:
        return None, None
    try:
        start = Start(repo, until, rule.get("created")) if until["kind"] in _NEEDS_GIT else None
        return test(repo, until, start), start.note if start else None
    except (ValueError, AttributeError, TypeError):
        return None, None  # a hand-edited condition that no longer parses is simply not met
    except OSError as exc:
        log_error(project, f"condition of {rule.get('id')}", exc)
        return None, None


def check(project: Project, rule: dict, repo: Repo | None = None):
    """The evidence that the rule's end condition is met, or None. The public single-rule check."""
    return evaluate(project, rule, repo)[0]
