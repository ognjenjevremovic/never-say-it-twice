"""Redaction: every string the plugin persists passes through `redact`."""
from __future__ import annotations

import re

MARK = "[redacted]"

# Matched from the keyword on, with a bounded suffix, so the scan stays linear and a long prefix
# (`SOME_SERVICE_..._PASSWORD`) is simply left in place.
_SECRET_KEY = (
    r"(?:password|passwd|pwd|secret|token|api[_-]?key|apikey|access[_-]?key|private[_-]?key|"
    r"client[_-]?secret)[\w.-]{0,80}?|(?<![\w.-])auth(?:orization)?"
)

_PEM_BEGIN = re.compile(r"-----BEGIN [A-Z ]{0,40}PRIVATE KEY-----")
_PEM_END = re.compile(r"-----END [A-Z ]{0,40}PRIVATE KEY-----")


def _redact_private_keys(text: str) -> str:
    """A private key block goes whole, up to its END line, or to the end of the text without one."""
    out, pos = [], 0
    while True:
        begin = _PEM_BEGIN.search(text, pos)
        if not begin:
            out.append(text[pos:])
            return "".join(out)
        out.append(text[pos:begin.start()] + MARK)
        end = _PEM_END.search(text, begin.end())
        if not end:
            return "".join(out)
        pos = end.end()


# Ordered: whole blocks and structured forms first, then key=value, then anything that looks random.
_PATTERNS = [
    (re.compile(r"(?<![a-zA-Z0-9+.-])([a-zA-Z][a-zA-Z0-9+.-]{0,30}://)[^/\s:@]{0,200}:\S{0,200}@(?=[^\s@]{0,200}(?:[/\s]|$))"),
     r"\1" + MARK + "@"),
    (re.compile(r"\b([Bb]earer)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 " + MARK),
    (re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"), MARK),
    (re.compile(
        r"sk-(?:ant-)?[A-Za-z0-9_-]{20,}|(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}"
        r"|github_pat_[A-Za-z0-9_]{30,}|npm_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]{10,}"
    ), MARK),
]

# `key: value` / `key=value` where the key names a secret. A value never starts at a quote or
# whitespace: a quoted value starts after its opening quote and runs to the matching quote or line end.
_KEY_VALUE = re.compile(
    r"(?i)(" + _SECRET_KEY + r")([\"']?[^\S\n]*[:=][^\S\n]*)(?!\[redacted\])"
    r"(?:(\")[^\S\n]*[^\s\"][^\"\n]*"
    r"|(')[^\S\n]*[^\s'][^'\n]*"
    r"|(?:(?:basic|bearer|token)[^\S\n]+)?[^\s\"',;][^\s,;]*)"
)


def _redact_value(m) -> str:
    key, separator, opening_quote = m.group(1), m.group(2), m.group(3) or m.group(4) or ""
    return f"{key}{separator}{opening_quote}{MARK}"


_CANDIDATE = re.compile(r"(?<![A-Za-z0-9+/=_-])[A-Za-z0-9+/=_-]{32,}(?![A-Za-z0-9+/=_-])")
_SEGMENT = re.compile(r"[A-Za-z0-9+=]{16,}")


def _looks_random(token: str) -> bool:
    """32+ characters of base64 or hex with a long letters-and-digits run (not a path or slug)."""
    for segment in _SEGMENT.findall(token):
        if re.search(r"[A-Za-z]", segment) and re.search(r"[0-9]", segment):
            return True
    return False


def redact(text: str) -> str:
    """Replace anything that looks like a secret with `[redacted]`."""
    if not text:
        return text
    text = _redact_private_keys(text)
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    text = _KEY_VALUE.sub(_redact_value, text)
    return _CANDIDATE.sub(lambda m: MARK if _looks_random(m.group(0)) else m.group(0), text)
