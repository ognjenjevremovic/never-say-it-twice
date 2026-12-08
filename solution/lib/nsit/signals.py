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
# A sentence ends at . ! ? or a line break; the question mark stays with its sentence.
_SENTENCE = re.compile(r"[^.!?\n]+[.!?]*")


def _statements(prompt: str) -> str:
    """The prompt without code, and without the sentences that ask a question."""
    text = prompt.replace("’", "'").replace("‘", "'")
    text = _TICKS.sub(" ", _FENCE.sub(" ", text))
    return "\n".join(s for s in _SENTENCE.findall(text) if not s.rstrip().endswith("?"))


def read(prompt) -> dict:
    """`{decision, repeat}` for a prompt. Slash commands, code and questions say neither."""
    if not isinstance(prompt, str) or prompt.lstrip().startswith("/"):
        return {"decision": False, "repeat": False}
    text = _statements(prompt)
    return {"decision": bool(_DECISION.search(text)), "repeat": bool(_REPEAT.search(text))}
