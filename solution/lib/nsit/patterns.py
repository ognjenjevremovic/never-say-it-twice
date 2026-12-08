"""Checks for patterns the plugin stores (globs and regexes): validated, never redacted.

A redacted pattern would be a different pattern, so a pattern that redaction would change is refused.
"""
from __future__ import annotations

import json
import re

from .redact import redact

SECRET_LIKE = "This pattern looks like it holds a secret; write it without the secret."
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def check_one_line(text: str, what: str = "a pattern") -> str:
    """Return `text`, or raise ValueError when it holds a newline or another control character."""
    if _CONTROL.search(text):
        raise ValueError(f"{what} must be one line, with no newline or other control character")
    return text


def check_secret_free(pattern: str) -> str:
    """Return `pattern`, or raise ValueError when redaction would change it (alone or JSON-encoded)."""
    encoded = json.dumps(pattern, ensure_ascii=False)
    if redact(pattern) != pattern or redact(encoded) != encoded:
        raise ValueError(SECRET_LIKE)
    return pattern
