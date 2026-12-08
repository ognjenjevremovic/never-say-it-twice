"""Similarity: whether two rules or instruction lines say the same thing, or touch the same thing.

`duplicate` is a Jaccard of token sets of at least 0.8 in the same direction: a negation attached to another
word, or alternatives in another order, make a reversal, which is related and never a duplicate. `related` holds when the overlap coefficient is at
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


NOT = "not"
NEGATIONS = frozenset("not no never dont doesnt didnt cannot cant shouldnt wont isnt arent".split())
NEGATION_PHRASES = {("instead", "of"), ("rather", "than")}
PREFER = frozenset("prefer prefers preferred favor favour choose".split())
GENERIC_VERBS = frozenset("use run add keep make".split())


def _words(text: str) -> list:
    """Lowercase words in order, stop words included; a back-ticked span stays one word. Every way of saying
    no (`not`, `never`, `don't`, `instead of`, `rather than`, `over` after "prefer") becomes `not`."""
    raw = []
    for i, part in enumerate(_TICKED.split(str(text or "").lower())):
        if i % 2:  # inside back-ticks
            ticked = " ".join(part.split())
            if ticked:
                raw.append(ticked)
            continue
        for word in _PUNCTUATION.sub("", part).split():
            word = word.rstrip(".").strip("-")
            if word and re.search(r"\w", word):
                raw.append(word)
    out, i = [], 0
    while i < len(raw):
        word = raw[i]
        if tuple(raw[i:i + 2]) in NEGATION_PHRASES:
            out.append(NOT)
            i += 2
            continue
        if word in NEGATIONS or (word == "over" and PREFER & set(out)):
            word = NOT
        out.append(word)
        i += 1
    return out


def normalise(text: str) -> list:
    """Lowercase tokens in order, without stop words; a back-ticked span stays one token."""
    return [w for w in _words(text) if w not in STOP_WORDS]


def tokens(text: str) -> set:
    return set(normalise(text))


def _family_order(words: list) -> tuple:
    """For each family, its members in the order the text first names them."""
    found = set(words)
    orders = []
    for names, context in FAMILIES:
        order = []
        if not context or found & set(context):
            for word in words:
                member = names.get(word)
                if member and member not in order:
                    order.append(member)
        orders.append(tuple(order))
    return tuple(orders)


def direction(text: str) -> tuple:
    """What the text's negations attach to (the next word that is not a stop word or a generic verb), and
    the order its alternatives come in. Two texts with the same words and another direction say the opposite."""
    words = _words(text)
    negated = set()
    for i, word in enumerate(words):
        if word == NOT:
            target = next((w for w in words[i + 1:] if w != NOT and w not in STOP_WORDS
                           and w not in GENERIC_VERBS), "")
            negated.add(target)
    return frozenset(negated), _family_order(words)


def duplicate(a: str, b: str) -> bool:
    """Nearly the same words (a Jaccard of DUPLICATE_AT) in the same direction."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False
    return len(ta & tb) / len(ta | tb) >= DUPLICATE_AT and direction(a) == direction(b)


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
