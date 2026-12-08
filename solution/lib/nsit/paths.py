"""Where the project is, and where the plugin keeps things inside it."""
from __future__ import annotations

import os
from pathlib import Path

PLUGIN_DIR = Path(".claude") / "never-say-it-twice"
LEDGER = PLUGIN_DIR / "memory.json"
STATE = PLUGIN_DIR / "state"
RULES_DIR = Path(".claude") / "rules"
RULE_FILE = RULES_DIR / "never-say-it-twice.md"


class Project:
    def __init__(self, root: Path):
        self.root = Path(root)

    @property
    def ledger(self) -> Path:
        return self.root / LEDGER

    @property
    def state(self) -> Path:
        return self.root / STATE

    @property
    def rule_file(self) -> Path:
        return self.root / RULE_FILE

    @property
    def is_home(self) -> bool:
        """The home folder: its `.claude/rules/` is the user's own and loads in every project."""
        try:
            return self.root.resolve() == Path.home().resolve()
        except (OSError, RuntimeError):
            return False

    def rel(self, path: Path) -> str:
        try:
            return str(Path(path).relative_to(self.root))
        except ValueError:
            return str(path)


def cli_project(cwd: str | None = None) -> Project:
    """NSIT_PROJECT_DIR, else CLAUDE_PROJECT_DIR, else the nearest folder with plugin data or .git."""
    for var in ("NSIT_PROJECT_DIR", "CLAUDE_PROJECT_DIR"):
        if os.environ.get(var):
            return Project(Path(os.environ[var]))
    here = Path(cwd or os.getcwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / PLUGIN_DIR).is_dir() or (folder / ".git").exists():
            return Project(folder)
    return Project(here)


def hook_project(event: dict | None) -> Project:
    """CLAUDE_PROJECT_DIR, else the event's cwd, else the current folder."""
    if os.environ.get("CLAUDE_PROJECT_DIR"):
        return Project(Path(os.environ["CLAUDE_PROJECT_DIR"]))
    if isinstance(event, dict) and isinstance(event.get("cwd"), str) and event["cwd"]:
        return Project(Path(event["cwd"]))
    return Project(Path(os.getcwd()))
