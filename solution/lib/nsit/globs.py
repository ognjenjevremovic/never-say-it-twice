"""Gitignore-style globs, matched against paths relative to the project root.

`*` and `?` stay inside one folder, `**` crosses folders and `**/` also matches no folder,
`{a,b}` is either, `[abc]` is a character class, a trailing `/` means everything in that folder,
and a glob without `/` matches at any depth. Shared by folder scopes and blocked paths.
"""
from __future__ import annotations

import re
from functools import lru_cache


def _closing(glob: str, start: int, open_: str, close: str) -> int:
    """Index of the bracket that closes the one at `start`, or -1."""
    depth = 0
    for i in range(start, len(glob)):
        if glob[i] == open_:
            depth += 1
        elif glob[i] == close:
            depth -= 1
            if depth == 0:
                return i
    return -1


def _split_top(body: str) -> list:
    parts, depth, current = [], 0, ""
    for c in body:
        if c == "," and depth == 0:
            parts.append(current)
            current = ""
            continue
        depth += (c == "{") - (c == "}")
        current += c
    return parts + [current]


def _translate(glob: str) -> str:
    out, i, n = [], 0, len(glob)
    while i < n:
        c = glob[i]
        if glob.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif glob.startswith("**", i):
            out.append(".*")
            i += 2
        elif c == "*":
            out.append("[^/]*")
            i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        elif c == "[" and glob.find("]", i + 2) != -1:
            end = glob.find("]", i + 2)
            body = glob[i + 1:end]
            negate = body[:1] in ("!", "^")
            body = re.sub(r"([\\\]^])", r"\\\1", body[1:] if negate else body)
            out.append(f"[^/{body}]" if negate else f"[{body}]")
            i = end + 1
        elif c == "{" and _closing(glob, i, "{", "}") != -1:
            end = _closing(glob, i, "{", "}")
            out.append("(?:" + "|".join(_translate(a) for a in _split_top(glob[i + 1:end])) + ")")
            i = end + 1
        else:
            out.append(re.escape(c))
            i += 1
    return "".join(out)


@lru_cache(maxsize=256)
def _compile(glob: str):
    glob = glob.strip()
    while glob.startswith("./"):
        glob = glob[2:]
    glob = glob.lstrip("/")
    if glob.endswith("/"):
        glob += "**"
    if "/" not in glob:
        glob = "**/" + glob
    return re.compile(_translate(glob), re.DOTALL)


def matches(path: str, globs) -> bool:
    """Whether the relative `path` matches any of `globs` (a list of globs, or one glob)."""
    if isinstance(globs, str):
        globs = [globs]
    path = str(path)
    while path.startswith("./"):
        path = path[2:]
    return any(_compile(g).fullmatch(path) for g in globs if isinstance(g, str) and g.strip())
