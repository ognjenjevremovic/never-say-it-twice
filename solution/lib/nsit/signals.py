"""Does a prompt read like a decision, or like a correction said before? Phrases only, no model."""
from __future__ import annotations

import re

_DECISION = re.compile(
    r"\b(?:"
    r"from now on|going forward|from here on"
    r"|always|never|don't ever|do not ever"
    r"|we decided|we agreed|let's agree|we use|we don't use"
    r"|remember (?:that|to)"
    r"|rather than"
    r"|stop (?:using|doing|running)|no more"
    r"|leave\b[^.!?\n]{1,60}?\balone"
    r"|make sure (?:to|you always)"
    r"|the rule is"
    r"|prefer\b[^.!?\n]{1,60}?\bover"
    r")\b",
    re.IGNORECASE,
)
# Decision words only outside a task sentence: "Keep the flag until the migration is done" is a decision,
# "Run the tests until they pass" is the task. A place ("here", "in this project") or a file name is said of
# decisions as often as of tasks, so it does not make a task sentence (REVIEW-11 N2).
_WEAK = re.compile(r"\b(?:until|instead of|for now)\b", re.IGNORECASE)
_TASK = re.compile(
    r"\b(?:keep going|keep at it|carry on|keep trying|continue|retry|later)\b"
    r"|\bthis (?:function|loop|method|block|line|one)\b"
    r"|\buntil (?:the )?(?:tests?|build|ci|it|they|everything|all(?: the)? tests)\b[^.!?\n]{0,40}?"
    r"\b(?:pass(?:es)?|green|compiles?|builds?|succeeds?)\b",
    re.IGNORECASE,
)
_SUBJECT = re.compile(r"^\W*(?:we|i|you|our|the team|everyone|nobody)\b", re.IGNORECASE)

# Phrases that arm the Stop gate: a rule said outright, not a word that tasks use too.
_STRONG = re.compile(
    r"\b(?:"
    r"from now on|going forward|from here on"
    r"|we decided|we agreed|let's agree|the rule is|remember (?:that|to)"
    r"|don't ever|do not ever|stop (?:using|doing|running)|no more(?! than)"
    r")\b",
    re.IGNORECASE,
)
_NOT_A_VERB = (
    r"the|a|an|this|that|these|those|it|its|my|our|your|their|so|too|very|been|was|is|are|were|be|mind"
    r"|ever|again|in|on|at|for|with|of|to|when|if|and|or|but|not|happens|fails|works|returns|seems|gets|has|had"
    # a complaint or a report, not an order: "you always break the build", "we never got the email"
    r"|break|breaks|forget|forgets|got|did|saw|heard|knew|found|went|came|made|took|gave|told|said|thought"
    r"|(?!(?:need|feed|seed|proceed|succeed|exceed|embed|speed)\b)[a-z]+ed"
)
# `always`/`never` and then a verb, where an order starts: a sentence or clause start, or after we/you.
_ORDER = re.compile(
    r"(?:^|[,:;]|\b(?:we|you)(?:\s+(?:should|must))?)\s*(?:please\s+)?(?:always|never)\s+"
    r"(?!(?:" + _NOT_A_VERB + r")\b)[a-z]+",
    re.IGNORECASE,
)

_REPEAT = re.compile(
    r"\b(?:"
    r"i told you|again|how many times"
    r"|keep (?:forgetting|doing|using|running)"
    r"|still (?:using|doing|running)"
    r"|as i said"
    r")\b",
    re.IGNORECASE,
)

_FENCE = re.compile(r"```.*?(?:```|$)", re.DOTALL)
_TICKS = re.compile(r"`[^`\n]*`")
# A sentence ends at . ! or ? followed by whitespace or the end, or at a line break, so a dot inside
# `setup.py` or `v1.2` does not end it. The terminator stays with its sentence.
_SENTENCE = re.compile(r"[^\n]+?(?:[.!?]+(?=\s|$)|$)", re.MULTILINE)
_ASKS = re.compile(
    r"^\W*(?:what|why|how|which|who|where|should|can|could|would|will|is|are|was|were|did"
    r"|do(?!\s+not\b)|does)\b",
    re.IGNORECASE,
)
# "..., right?" after a statement only asks for agreement: the statement still stands.
_TAG = re.compile(
    r",\s*(?:right|ok|okay|yes|yeah|correct|agreed|alright|fine|got it|understood|clear"
    r"|(?:is|are|do|does|did|will|would|can|should|have|has)n't\s+\w+)\s*\?+$",
    re.IGNORECASE,
)


def _code_free(prompt: str) -> str:
    text = prompt.replace("\u2019", "'").replace("\u2018", "'")
    return _TICKS.sub(" ", _FENCE.sub(" ", text))


def _statement(sentence: str) -> str | None:
    """The sentence when it states something, or None when it asks."""
    sentence = sentence.strip()
    if _ASKS.match(sentence):
        return None
    if sentence.endswith("?"):
        tag = _TAG.search(sentence)
        return sentence[:tag.start()] if tag else None
    return sentence


def _task(sentence: str) -> bool:
    return not _SUBJECT.match(sentence) and bool(_TASK.search(sentence))


def _decides(sentence: str) -> bool:
    return bool(_DECISION.search(sentence)) or (bool(_WEAK.search(sentence)) and not _task(sentence))


def _strong(sentence: str) -> bool:
    return bool(_STRONG.search(sentence)) or bool(_ORDER.search(sentence.strip(" \t\"'(")))


def read(prompt) -> dict:
    """`{decision, repeat, strong}` for a prompt. Slash commands and code say none; questions are never
    decisions, but a repeated correction is often asked as one. `strong` is a decision said outright."""
    if not isinstance(prompt, str) or prompt.lstrip().startswith("/"):
        return {"decision": False, "repeat": False, "strong": False}
    text = _code_free(prompt)
    statements = [s for s in map(_statement, _SENTENCE.findall(text)) if s]
    return {"decision": any(map(_decides, statements)), "repeat": bool(_REPEAT.search(text)),
            "strong": any(map(_strong, statements))}
