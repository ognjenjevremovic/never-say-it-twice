"""Glob matching for folder rules and blocked paths, with the semantics of Claude Code's rule examples.

`*` and `?` stay inside one folder, `**` crosses folders (`**/` also matches none), `{a,b}` picks one,
a pattern without `/` matches at any depth, dot-files match like any file, and a trailing `/` means
everything in that folder. Paths are relative to the project root.

Matching works folder by folder with dynamic programming, never with a backtracking regex, so its cost
stays proportional to glob length times path length.
"""
from __future__ import annotations

import posixpath
from functools import lru_cache

from .patterns import check_one_line, check_secret_free

MAX_LENGTH = 200
MAX_ALTERNATIVES = 10
MAX_GLOBSTARS = 8


def _first_group(glob: str):
    """(start, end, options) of the first top-level brace group, or None. ValueError if unbalanced."""
    depth, start = 0, None
    for i, c in enumerate(glob):
        if c == "{":
            if depth == 0:
                start = i
            depth += 1
        elif c == "}":
            depth -= 1
            if depth < 0:
                raise ValueError(f"unbalanced '}}' in {glob!r}")
            if depth == 0:
                options, level, piece = [], 0, ""
                for ch in glob[start + 1:i]:
                    if ch == "," and level == 0:
                        options.append(piece)
                        piece = ""
                        continue
                    level += (ch == "{") - (ch == "}")
                    piece += ch
                options.append(piece)
                return start, i, options
    if depth:
        raise ValueError(f"unbalanced '{{' in {glob!r}")
    return None


def _count(glob: str) -> int:
    """How many globs the braces expand to, without expanding them."""
    group = _first_group(glob)
    if group is None:
        return 1
    start, end, options = group
    return sum(_count(option) for option in options) * _count(glob[end + 1:])


def _expand(glob: str) -> list:
    group = _first_group(glob)
    if group is None:
        return [glob]
    start, end, options = group
    head, tail = glob[:start], glob[end + 1:]
    return [x for option in options for x in _expand(head + option + tail)]


def _segments(glob: str) -> tuple:
    while glob.startswith("./"):
        glob = glob[2:]
    if glob.endswith("/"):
        glob += "**"
    if "/" not in glob:
        glob = "**/" + glob
    parts = [p for p in glob.split("/") if p]
    collapsed = []
    for part in parts:
        if not (part == "**" and collapsed and collapsed[-1] == "**"):
            collapsed.append(part)
    return tuple(collapsed)


@lru_cache(maxsize=256)
def _compiled(glob: str) -> tuple:
    return tuple(_segments(g) for g in _expand(glob))


def _name_matches(pattern: str, name: str) -> bool:
    """One folder or file name against `*` (any run, also `**` inside a name) and `?` (one character)."""
    pattern = pattern.replace("**", "*")
    n = len(name)
    row = [True] + [False] * n  # row[j]: pattern so far matches name[:j]
    for c in pattern:
        if c == "*":
            for j in range(1, n + 1):
                row[j] = row[j] or row[j - 1]
        else:
            row = [False] + [row[j] and (c == "?" or c == name[j]) for j in range(n)]
    return row[n]


def _path_matches(segments: tuple, names: list) -> bool:
    """`**` matches any number of names, including none; other segments match one name each."""
    n = len(names)
    row = [True] + [False] * n  # row[j]: segments so far match names[:j]
    for segment in segments:
        if segment == "**":
            for j in range(1, n + 1):
                row[j] = row[j] or row[j - 1]
        else:
            row = [False] + [row[j] and _name_matches(segment, names[j]) for j in range(n)]
    return row[n]


def check(glob: str) -> str:
    """Return the glob, stripped, or raise ValueError saying what is wrong with it."""
    check_one_line(glob, "a glob")
    glob = glob.strip()
    if not glob:
        raise ValueError("a glob must not be empty")
    if len(glob) > MAX_LENGTH:
        raise ValueError(f"a glob may be at most {MAX_LENGTH} characters long")
    if glob.count("**") > MAX_GLOBSTARS:
        raise ValueError(f"a glob may hold at most {MAX_GLOBSTARS} `**`")
    if glob.startswith(("/", "~")):
        raise ValueError(f"{glob!r} is absolute; globs are relative to the project root")
    if _count(glob) > MAX_ALTERNATIVES:
        raise ValueError(f"{glob!r} expands to more than {MAX_ALTERNATIVES} alternatives")
    for option in _expand(glob):
        if ".." in option.split("/"):
            raise ValueError(f"{glob!r} leaves the project ('..' is not allowed)")
    return check_secret_free(glob)


def validate(globs) -> list:
    """The one check for every glob the plugin stores. Returns them cleaned and without duplicates;
    raises ValueError with the reason for the first bad one."""
    found = []
    for glob in globs:
        glob = check(glob)
        if glob not in found:
            found.append(glob)
    if not found:
        raise ValueError("at least one glob is needed")
    return found


def parse(text: str) -> list:
    """Split `glob[,glob…]` at top-level commas (not inside braces), then `validate` them."""
    check_one_line(text, "a glob")
    parts, level, piece = [], 0, ""
    for ch in text:
        if ch == "," and level == 0:
            parts.append(piece)
            piece = ""
            continue
        level += (ch == "{") - (ch == "}")
        piece += ch
    parts.append(piece)
    return validate([p for p in parts if p.strip()])


def matches(path: str, globs) -> bool:
    """Does the project-relative `path` match any of `globs`? A path that leaves the root never does."""
    path = posixpath.normpath(str(path).replace("\\", "/"))
    if path in (".", "..") or path.startswith(("../", "/")):
        return False
    names = path.split("/")
    return any(_path_matches(segments, names) for g in globs for segments in _compiled(g))
