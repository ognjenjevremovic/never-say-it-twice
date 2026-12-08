"""Glob matching for folder rules and blocked paths, with the semantics of Claude Code's rule examples.

`*` and `?` stay inside one folder, `**` crosses folders (`**/` also matches none), `{a,b}` picks one,
a pattern without `/` matches at any depth, dot-files match like any file, and a trailing `/` means
everything in that folder. Paths are relative to the project root.
"""
from __future__ import annotations

import posixpath
import re
from functools import lru_cache


def _expand(glob: str) -> list:
    """Expand the first brace group, recursively. Raises ValueError on unbalanced braces."""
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
                head, tail = glob[:start], glob[i + 1:]
                return [x for option in options for x in _expand(head + option + tail)]
    if depth:
        raise ValueError(f"unbalanced '{{' in {glob!r}")
    return [glob]


def _clean(path: str) -> str:
    while path.startswith("./"):
        path = path[2:]
    return path


def _translate(glob: str) -> str:
    glob = _clean(glob)
    if glob.endswith("/"):
        glob += "**"
    if "/" not in glob:
        glob = "**/" + glob
    out, i, n = [], 0, len(glob)
    while i < n:
        if glob.startswith("**", i):
            if glob.startswith("**/", i):
                out.append("(?:.*/)?")
                i += 3
            else:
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


@lru_cache(maxsize=256)
def _compiled(glob: str):
    return re.compile("|".join(f"(?:{_translate(g)})" for g in _expand(glob)), re.S)


def check(glob: str) -> str:
    """Return the glob, stripped, or raise ValueError saying what is wrong with it."""
    glob = glob.strip()
    if not glob:
        raise ValueError("a glob must not be empty")
    if glob.startswith(("/", "~")):
        raise ValueError(f"{glob!r} is absolute; globs are relative to the project root")
    for option in _expand(glob):
        if ".." in option.split("/"):
            raise ValueError(f"{glob!r} leaves the project ('..' is not allowed)")
    return glob


def validate(globs) -> list:
    """Return the globs, stripped, or raise ValueError naming the first one that cannot be used."""
    found = []
    for glob in globs:
        if not isinstance(glob, str):
            raise ValueError(f"{glob!r} is not a glob")
        if any(ord(c) < 32 or ord(c) == 127 for c in glob):
            raise ValueError(f"{glob!r} holds a control character")
        glob = check(glob)
        _compiled(glob)
        found.append(glob)
    return found


def parse(text: str) -> list:
    """Split `glob[,glob…]` at top-level commas (not inside braces), check each, drop duplicates."""
    parts, level, piece = [], 0, ""
    for ch in text:
        if ch == "," and level == 0:
            parts.append(piece)
            piece = ""
            continue
        level += (ch == "{") - (ch == "}")
        piece += ch
    parts.append(piece)
    found = []
    for part in parts:
        if not part.strip():
            continue
        glob = check(part)
        if glob not in found:
            found.append(glob)
    if not found:
        raise ValueError("at least one glob is needed")
    return found


def matches(path: str, globs) -> bool:
    """Does the project-relative `path` match any of `globs`? A path that leaves the root never does."""
    path = posixpath.normpath(str(path).replace("\\", "/"))
    if path == ".." or path.startswith(("../", "/")):
        return False
    return any(_compiled(g).fullmatch(path) for g in globs)
