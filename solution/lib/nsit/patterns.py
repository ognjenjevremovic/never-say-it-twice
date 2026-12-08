"""Checks for patterns the plugin stores (globs and regexes): validated, never redacted.

A redacted pattern would be a different pattern, so a pattern that redaction would change is refused.
"""
from __future__ import annotations

import json

from .redact import redact

SECRET_LIKE = "This pattern looks like it holds a secret; write it without the secret."


def check_secret_free(pattern: str) -> str:
    """Return `pattern`, or raise ValueError when redaction would change it (alone or JSON-encoded)."""
    encoded = json.dumps(pattern, ensure_ascii=False)
    if redact(pattern) != pattern or redact(encoded) != encoded:
        raise ValueError(SECRET_LIKE)
    return pattern
