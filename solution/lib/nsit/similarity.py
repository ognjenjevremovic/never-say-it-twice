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

PACKAGES = ("install", "installs", "installing", "installed", "package", "packages", "dependency",
            "dependencies", "deps", "lockfile", "lockfiles", "workspace", "workspaces")


class Family:
    """Alternatives: `names` maps a word to its member; a member in `gated` counts only next to a word of
    `context` ("single" names a kind of quote only next to "quotes"); `subjects` are words that say two texts
    naming different members are about the same thing (installing packages, running tests)."""

    def __init__(self, names: dict, subjects=(), context=(), gated=()):
        self.names, self.subjects, self.context, self.gated = names, frozenset(subjects), frozenset(context), \
            frozenset(gated)

    def members(self, words) -> list:
        """The members the words name, in the order they first appear."""
        found, seen = [], set(words)
        for word in (part for w in words for part in w.split()):  # a back-ticked command counts too
            member = self.names.get(word)
            if member and member not in found and (member not in self.gated or seen & self.context):
                found.append(member)
        return found


def _same(*words) -> dict:
    return {w: w for w in words}


FAMILIES = [
    Family(_same("npm", "pnpm", "yarn", "bun"), PACKAGES + ("script", "scripts")),
    Family(_same("jest", "vitest", "mocha"), ("test", "tests", "testing", "spec", "specs", "unit")),
    Family({"tab": "tabs", "tabs": "tabs", "space": "spaces", "spaces": "spaces"},
           ("indent", "indents", "indentation", "indenting")),
    Family(_same("single", "double"), ("quote", "quotes", "string", "strings"), ("quote", "quotes"),
           ("single", "double")),
    Family(_same("pip", "poetry", "uv", "pipenv"), PACKAGES + ("venv", "virtualenv", "environment")),
    Family(_same("rest", "graphql"), ("api", "apis", "endpoint", "endpoints"), ("api", "apis"), ("rest",)),
    Family(_same("class", "function"), ("component", "components"), ("component", "components"),
           ("class", "function")),
]
# Words that make a text about the whole project rather than one part of it: "use yarn for everything".
GENERAL = frozenset("everything anything all project repo repository here always".split())

_TICKED = re.compile(r"`([^`]+)`")
_PUNCTUATION = re.compile(r"[^\w\s./-]")


NOT = "not"
NEGATIONS = frozenset("not no never dont doesnt didnt cannot cant shouldnt wont isnt arent".split())
NEGATION_PHRASES = {("instead", "of"), ("rather", "than")}
PREFER = frozenset("prefer prefers preferred favor favour choose".split())
GENERIC_VERBS = frozenset("use run add keep make leave prefer".split())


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
    return tuple(tuple(family.members(words)) for family in FAMILIES)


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


def _salient(words: list) -> set:
    """The tokens that say what a text is about: no stop words, negations, generic verbs or family members."""
    named = {w for family in FAMILIES for w in words if family.names.get(w) in family.members(words)}
    return {w for w in words if w not in STOP_WORDS and w != NOT and w not in GENERIC_VERBS and w not in named}


def _same_subject(family: Family, sa: set, sb: set) -> bool:
    """Whether two texts naming different members of a family are about the same thing: they share a salient
    word, both name the family's subject, or one is about the whole project and the other about it or its subject."""
    if sa & sb:
        return True
    general_a, general_b = sa <= GENERAL, sb <= GENERAL
    subject_a, subject_b = bool(sa & family.subjects), bool(sb & family.subjects)
    return (subject_a and subject_b) or (general_a and (general_b or subject_b)) or (general_b and subject_a)


def related(a: str, b: str) -> bool:
    """Nearly the same words (a duplicate or a reversal); or at least two shared salient tokens covering half
    of the shorter text's; or different members of one family about the same subject."""
    wa, wb = _words(a), _words(b)
    ta, tb = set(normalise(a)), set(normalise(b))
    if not ta or not tb:
        return False
    if len(ta & tb) / len(ta | tb) >= DUPLICATE_AT:
        return True
    sa, sb = _salient(wa), _salient(wb)
    shared = sa & sb
    if len(shared) >= 2 and len(shared) / min(len(sa), len(sb)) >= RELATED_AT:
        return True
    for family in FAMILIES:
        ma, mb = set(family.members(wa)), set(family.members(wb))
        if ma and mb and ma != mb and _same_subject(family, sa, sb):
            return True
    return False
