"""Similarity: whether two rules or instruction lines say the same thing, or touch the same thing.

`duplicate` is a Jaccard of token sets of at least 0.8. `related` holds when the overlap coefficient is at
least 0.5 with two shared tokens, or when the two name different members of one family of alternatives
(npm and pnpm, tabs and spaces) and share a token. Deterministic and cheap; no model is asked.
"""
from __future__ import annotations

import re

DUPLICATE_AT = 0.8
RELATED_AT = 0.5

STOP_WORDS = frozenset("""
a an the and or but if then so to of in on at by for from into onto with as is are was were be been being am
it its this that these those there here we our us you your i me my they them their he she his her
please should must shall will would can could may might do does did just also always every each all any
very really
""".split())

# Each family: the words that name its members (word -> member), and words a text must hold for its
# members to count ("single" names a kind of quote only next to "quotes").
FAMILIES = [
    ({w: w for w in ("npm", "pnpm", "yarn", "bun")}, ()),
    ({w: w for w in ("jest", "vitest", "mocha")}, ()),
    ({"tab": "tabs", "tabs": "tabs", "space": "spaces", "spaces": "spaces"}, ()),
    ({"single": "single", "double": "double"}, ("quote", "quotes")),
    ({w: w for w in ("pip", "poetry", "uv", "pipenv")}, ()),
    ({"rest": "rest", "graphql": "graphql"}, ()),
    ({"class": "class", "function": "function"}, ("component", "components")),
]

_TICKED = re.compile(r"`([^`]+)`")
_PUNCTUATION = re.compile(r"[^\w\s./-]")


def normalise(text: str) -> list:
    """Lowercase tokens in order, without stop words; a back-ticked span stays one token."""
    out = []
    for i, part in enumerate(_TICKED.split(str(text or "").lower())):
        if i % 2:  # inside back-ticks
            ticked = " ".join(part.split())
            if ticked:
                out.append(ticked)
            continue
        for word in _PUNCTUATION.sub("", part).split():
            word = word.rstrip(".").strip("-")
            if word and word not in STOP_WORDS and re.search(r"\w", word):
                out.append(word)
    return out


def tokens(text: str) -> set:
    return set(normalise(text))


def duplicate(a: str, b: str) -> bool:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False
    return len(ta & tb) / len(ta | tb) >= DUPLICATE_AT


def _members(token_set: set, family) -> set:
    names, context = family
    words = {w for t in token_set for w in t.split()}
    if context and not words & set(context):
        return set()
    return {names[w] for w in words if w in names}


def related(a: str, b: str) -> bool:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False
    shared = ta & tb
    if len(shared) / len(ta | tb) >= DUPLICATE_AT:
        return True
    if len(shared) >= 2 and len(shared) / min(len(ta), len(tb)) >= RELATED_AT:
        return True
    if not shared:
        return False
    for family in FAMILIES:
        ma, mb = _members(ta, family), _members(tb, family)
        if ma and mb and ma != mb:
            return True
    return False
