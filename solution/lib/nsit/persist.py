"""The only way the plugin writes files: redacted, atomic, inside the project."""
from __future__ import annotations

import fcntl
import json
import os
import tempfile
import traceback
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .paths import Project
from .redact import redact


def redact_all(value):
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [redact_all(v) for v in value]
    if isinstance(value, dict):
        return {k: redact_all(v) for k, v in value.items()}
    return value


class OutsideProject(Exception):
    pass


def _inside(project: Project, path: Path) -> Path:
    """Refuse a path whose folder resolves outside the project (a symlinked folder, say)."""
    path = Path(path)
    root = os.path.realpath(project.root)
    folder = os.path.realpath(path.parent)
    if folder != root and not folder.startswith(root + os.sep):
        raise OutsideProject(f"refusing to write {project.rel(path)}: it resolves outside the project")
    return path


def _write_atomic(project: Project, path: Path, text: str) -> bool:
    """Write text as is, atomically. Returns False when the file already held exactly that."""
    path = _inside(project, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if path.read_text(encoding="utf-8") == text:
            return False
    except (FileNotFoundError, UnicodeDecodeError):
        pass
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise
    return True


def write_text(project: Project, path: Path, text: str) -> bool:
    """Atomically write redacted text. Returns False when the file already held exactly that."""
    return _write_atomic(project, path, redact(text))


def write_json(project: Project, path: Path, data) -> bool:
    """Atomically write JSON whose string values are redacted; the serialized text is not rescanned."""
    return _write_atomic(project, path, json.dumps(redact_all(data), indent=2, ensure_ascii=False) + "\n")


def rewrite_person_file(project: Project, path: Path, data: bytes) -> None:
    """Atomically replace a file the person wrote with these bytes, keeping its mode.

    Only for taking out a line named in `--replaces-line`: the rest of the file is theirs, not the
    plugin's, so it is written back as it was, not redacted.
    """
    path = _inside(project, path)
    mode = path.stat().st_mode & 0o7777
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def remove(project: Project, path: Path) -> bool:
    try:
        _inside(project, path).unlink()
        return True
    except FileNotFoundError:
        return False


def ensure_state(project: Project) -> Path:
    state = project.state
    ignore = _inside(project, state / ".gitignore")
    state.mkdir(parents=True, exist_ok=True)
    if not ignore.exists():
        write_text(project, ignore, "*\n")
    return state


@contextmanager
def locked(project: Project, name: str):
    """Hold an exclusive `fcntl` lock on `state/<name>` for a read-modify-write."""
    path = _inside(project, ensure_state(project) / name)
    with open(path, "a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def log_error(project: Project, where: str, exc: BaseException) -> None:
    """Append one redacted line to state/errors.log. Never raises."""
    try:
        state = ensure_state(project)
        last = traceback.extract_tb(exc.__traceback__)[-1:] if exc.__traceback__ else []
        at = f" at {Path(last[0].filename).name}:{last[0].lineno}" if last else ""
        line = f"{utc_now()} {where}: {type(exc).__name__}: {exc}{at}"
        line = redact(" ".join(line.split()))[:500]
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(str(state / "errors.log"), flags, 0o644)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass
