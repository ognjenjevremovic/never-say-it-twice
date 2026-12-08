"""Per-session scratch in `state/sessions/<session_id>.json`."""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from . import persist
from .paths import Project
from .redact import redact

EXCERPT_LIMIT = 280
REDACT_WINDOW = 2000
KEEP_DAYS = 7


def _file(project: Project, session_id: str) -> Path:
    name = re.sub(r"[^A-Za-z0-9_-]", "", session_id)[:80]
    if name != session_id or not name:
        name = "s-" + hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:24]
    return project.state / "sessions" / f"{name}.json"


def load(project: Project, session_id: str | None) -> dict:
    if not session_id:
        return {}
    try:
        data = json.loads(_file(project, session_id).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def update(project: Project, session_id: str | None, change) -> dict:
    """Load the session's state, let `change(state)` edit it, and save it. No-op without a session."""
    if not session_id:
        return {}
    with persist.locked(project, "sessions.lock"):
        data = load(project, session_id)
        data["session"] = session_id
        change(data)
        data["updated"] = persist.utc_now()
        persist.write_json(project, _file(project, session_id), data)
    return data


def excerpt(text: str) -> str:
    """Redact a bounded window of the prompt first, then cut it, so no secret is cut in half."""
    text = str(text)
    window = text[:REDACT_WINDOW]
    if len(text) > REDACT_WINDOW and not text[REDACT_WINDOW].isspace():
        # The window cut a word in two. Drop its first half, unless the window is that one word:
        # then no whitespace collapses and the excerpt ends long before the cut.
        cut = len(window)
        while cut and not window[cut - 1].isspace():
            cut -= 1
        window = window[:cut] or window
    return redact(" ".join(window.split()))[:EXCERPT_LIMIT]


def prune(project: Project, days: int = KEEP_DAYS) -> None:
    folder = project.state / "sessions"
    if not folder.is_dir():
        return
    cutoff = time.time() - days * 86400
    for path in folder.glob("*.json"):
        if path.stat().st_mtime < cutoff:
            persist.remove(project, path)
