"""Does a prompt read like a decision, or like a correction said before? Phrases only, no model."""
from __future__ import annotations

import re

_DECISION = re.compile(
    r"\b(?:"
    r"from now on|going forward|from here on"
    r"|always|never|don't ever|do not ever"
    r"|we decided|we agreed|let's agree|we use|we don't use"
    r"|remember (?:that|to)"
    r"|instead of|rather than"
    r"|stop (?:using|doing|running)|no more"
    r"|until|for now"
    r"|leave\b[^.!?\n]{1,60}?\balone"
    r"|make sure (?:to|you always)"
    r"|the rule is"
    r"|prefer\b[^.!?\n]{1,60}?\bover"
    r")\b",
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


def read(prompt) -> dict:
    """`{decision, repeat}` for a prompt. Slash commands and code say neither; questions are never
    decisions, but a repeated correction is often asked as one."""
    if not isinstance(prompt, str) or prompt.lstrip().startswith("/"):
        return {"decision": False, "repeat": False}
    text = _code_free(prompt)
    statements = "\n".join(s for s in map(_statement, _SENTENCE.findall(text)) if s)
    return {"decision": bool(_DECISION.search(statements)), "repeat": bool(_REPEAT.search(text))}
