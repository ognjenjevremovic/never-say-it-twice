"""Redaction: every string the plugin persists passes through `redact`."""
from __future__ import annotations

import re

MARK = "[redacted]"

# Matched from the keyword on, with a bounded suffix, so the scan stays linear and a long prefix
# (`SOME_SERVICE_..._PASSWORD`) is simply left in place.
_SECRET_KEY = (
    r"(?:password|passwd|pwd|passphrase|secret|token|api[_-]?key|apikey|access[_-]?key|private[_-]?key|"
    r"client[_-]?secret)[\w.-]{0,80}?|(?<![\w.-])auth(?:orization)?"
)
# A secret named in words: the whole word only, so `tokenizer` and `secretary` say nothing.
_SPOKEN_KEY = (
    r"\b(?:passwords?|passwd|pwds?|passphrases?|secrets?|tokens?|api[ _-]?keys?|apikeys?|access[ _-]?keys?"
    r"|private[ _-]?keys?|client[ _-]?secrets?)\b"
)

_PEM_BEGIN = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
_PEM_END = re.compile(r"-----END [A-Z ]*PRIVATE KEY-----")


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
    (re.compile(r"([Bb]earer)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 " + MARK),
    (re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"), MARK),
    (re.compile(
        r"sk-(?:ant-)?[A-Za-z0-9_-]{20,}|(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}"
        r"|github_pat_[A-Za-z0-9_]{30,}|npm_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]{10,}"
    ), MARK),
]

# A value never starts at a quote or whitespace: a quoted value starts after its opening quote and runs
# to the matching quote or line end.
_VALUE = (
    r"(?!\[redacted\])"
    r"(?:(\")[^\S\n]*[^\s\"][^\"\n]*"
    r"|(')[^\S\n]*[^\s'][^'\n]*"
    r"|(?:(?:basic|bearer|token)[^\S\n]+)?[^\s\"',;][^\s,;]*)"
)
# `key: value` / `key=value` where the key names a secret.
_KEY_VALUE = re.compile(r"(?i)(" + _SECRET_KEY + r")([\"']?[^\S\n]*[:=](?!>)[^\S\n]*)" + _VALUE)
# The same said in words ("the password is …", "the api key: …"): only a value that looks like a
# credential goes, so "the token is valid" stays prose.
_SAID_VALUE = re.compile(
    r"(?i)(" + _SPOKEN_KEY + r")("
    r"(?:[^\S\n]+(?:for|of|on|in)[^\S\n]+[\w.-]+)?"  # "the password for staging …"
    r"(?:[^\S\n]+(?:is|are|was|were)[^\S\n]+|[^\S\n]*(?:->|=>|[:=,])[^\S\n]*|[^\S\n]+))"
    r"(\"[^\"\n]*\"?|'[^'\n]*'?|[^\s,;\"']+)"
    r"((?:[^\S\n]*(?:,|[^\S\n]and)[^\S\n]*(?:and[^\S\n]+)?[^\s,;\"']+)*)"  # "…, X and Y"
)
# "log in with X as the password"
_SAID_BEFORE = re.compile(
    r"(?i)(?<!\S)([^\s,;\"']+)([^\S\n]+as[^\S\n]+(?:(?:the|my|our|your|a)[^\S\n]+)?" + _SPOKEN_KEY + r")"
)
_TRAILING = ".,;:!?)"


def _credential(value: str) -> bool:
    """Quoted, or has a digit or a symbol, or is long and mixed case, or a long hyphenated passphrase."""
    if value[:1] in "\"'":
        return True
    if not value or value == MARK:
        return False
    if re.search(r"[0-9]", value) or re.search(r"[^A-Za-z'\-]", value):
        return True
    mixed = bool(re.search(r"[A-Z]", value[1:])) and bool(re.search(r"[a-z]", value))
    return len(value) >= 12 and mixed or "-" in value and len(value) >= 20


# After an explicit "is", ":" or "=", only these words are prose; anything else is taken as the secret,
# so "the password is swordfish" goes and "the token is valid" stays (REVIEW-12 P1).
_PROSE = frozenset("""
valid invalid expired required missing wrong correct set unset stored hashed encrypted rotated revoked
empty blank safe same different changed ok fine out in on the a an not being used needed shared public
private case-sensitive that this it null none rotate injected short-lived long-lived unique optional
never always only still also now
""".split())
# Joining words a list of values never holds: "tokens were revoked, then reissued".
_JOINERS = frozenset("then so but or and which because since while when".split())
_API_VERSION = re.compile(r"v\d{1,2}(?:(?:alpha|beta)\d{1,2})?")
# `kubectl [flags] get secret NAME`: the name is a resource, not a value. Only flags may sit between
# `kubectl` and the verb, and the verb must come right before `secret`/`secrets`.
_KUBECTL_VERB = re.compile(
    r"\bkubectl(?:[^\S\n]+-[^\s;,]+(?:[^\S\n]+(?!(?:get|describe|delete)\b)[^\s;,-][^\s;,]*)?)*"
    r"[^\S\n]+(?:get|describe|delete)[^\S\n]+$"
)
_EXPLICIT = re.compile(r"\b(?:is|are|was|were)\b|[:=]|->", re.IGNORECASE)


def _said_value(value: str, explicit: bool, words=_PROSE):
    """`[redacted]` plus the sentence's trailing punctuation, or None to keep the value."""
    core = value if value[:1] in "\"'" else value.rstrip(_TRAILING)
    if not core or core == MARK:
        return None
    keep = core.lower() in words if explicit and core[:1] not in "\"'" else not _credential(core)
    return None if keep else MARK + value[len(core):]


def _redact_said(m) -> str:
    explicit = bool(_EXPLICIT.search(m.group(2)))
    if m.group(2).isspace() or not (explicit or "," in m.group(2)):
        # Only a space before it ("use password X"): an unquoted value of 6+ characters with a letter and a
        # digit, in any case, goes. Only two name shapes stay: an API version (`token v1beta1`) and the
        # resource after `kubectl get|describe|delete secret` (REVIEW-12 P3: never keep a secret).
        core = m.group(3).rstrip(_TRAILING)
        if (not re.fullmatch(r"(?=[^\"']*[A-Za-z])(?=[^\"']*[0-9])[^\"']{6,}", core)
                or _API_VERSION.fullmatch(core)
                or (m.group(1).lower() in ("secret", "secrets") and not m.group(2).strip()
                    and _KUBECTL_VERB.search(m.string, max(0, m.start() - 200), m.start(1)))):
            return m.group(0)
    first = _said_value(m.group(3), explicit)
    if first is None:
        return m.group(0)
    rest = re.sub(r"[^\s,;\"']+", lambda v: _said_value(v.group(0), explicit, _PROSE | _JOINERS) or v.group(0),
                  m.group(4))
    return f"{m.group(1)}{m.group(2)}{first}{rest}"


def _redact_said_before(m) -> str:
    value = _said_value(m.group(1), False)
    return m.group(0) if value is None else value + m.group(2)


def _redact_value(m) -> str:
    key, separator, opening_quote = m.group(1), m.group(2), m.group(3) or m.group(4) or ""
    return f"{key}{separator}{opening_quote}{MARK}"


_CANDIDATE = re.compile(r"(?<![A-Za-z0-9+/=_-])[A-Za-z0-9+/=_-]{32,}(?![A-Za-z0-9+/=_-])")
# Session and request ids: identifiers the record needs, not credentials.
_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_UNIT = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|[0-9]+")


def _word_like(part: str) -> bool:
    """A lower, UPPER or CamelCase word with at most two short numbers: `PaymentFormV2Container`, `v1`."""
    if part.isalpha() and (part.islower() or part.isupper()):
        return True
    if part.isdigit():
        return len(part) <= 8
    units = _UNIT.findall(part)
    if "".join(units) != part:
        return False
    numbers = [u for u in units if u.isdigit()]
    if len(numbers) > 2 or any(len(n) > 4 for n in numbers):
        return False
    words = [u for u in units if not u.isdigit()]
    if any(w.isupper() and len(w) > 5 for w in words):
        return False  # a long capital run with digits reads as base32, not an acronym
    return len(words) == 1 or all(len(w) >= 3 or w.isupper() for w in words)


def _word_like_segment(segment: str) -> bool:
    """Kebab-case, snake_case and CamelCase names are words; so are a UUID and an empty segment."""
    if _UUID.fullmatch(segment):
        return True
    return all(_word_like(part) for part in re.split(r"[-_]", segment) if part)


def _random_segment(segment: str) -> bool:
    return (len(segment) >= 16 and bool(re.search(r"[A-Za-z]", segment))
            and bool(re.search(r"[0-9]", segment)) and not _word_like_segment(segment))


def _redact_random(match) -> str:
    """A path keeps its word-like segments and loses only random ones; a token goes whole."""
    token = match.group(0)
    segments = token.split("/")
    odd = [s for s in segments if not _word_like_segment(s)]
    if not odd:
        return token
    if "+" in token or "=" in token or len(odd) * 2 >= len(segments):
        return MARK if re.search(r"[0-9]", token) else token  # the rule covers letters mixed with digits
    return "/".join(MARK if _random_segment(s) else s for s in segments)


_SCHEME_CHAR = re.compile(r"[a-zA-Z0-9+.-]")
_USERINFO = re.compile(r"[^/\s:@]+:[^/\s@]+@")


def _redact_url_credentials(text: str) -> str:
    """Any URL user and password (`scheme://` then `user:pass@`) the patterns above left, however long. From each
    `://`, so the scan stays linear: a superset of what ./check matches."""
    out, pos = [], 0
    for sep in re.finditer(r"://", text):
        start = sep.start()
        i = start
        while i > 0 and _SCHEME_CHAR.match(text[i - 1]):
            i -= 1
        if not re.search(r"[a-zA-Z]", text[i:start]) or sep.end() < pos:
            continue
        info = _USERINFO.match(text, sep.end())
        if info:
            out.append(text[pos:sep.end()] + MARK + "@")
            pos = info.end()
    out.append(text[pos:])
    return "".join(out)


def redact(text: str) -> str:
    """Replace anything that looks like a secret with `[redacted]`."""
    if not text:
        return text
    text = _redact_private_keys(text)
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    text = _KEY_VALUE.sub(_redact_value, text)
    text = _SAID_VALUE.sub(_redact_said, text)
    text = _SAID_BEFORE.sub(_redact_said_before, text)
    text = _CANDIDATE.sub(_redact_random, text)
    return _redact_url_credentials(text)
