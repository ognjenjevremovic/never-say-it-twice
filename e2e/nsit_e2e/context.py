"""What a scenario's assertions can look at: the project copy, the transcripts and the instruction log."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .stream import Transcript

REPO = Path(__file__).resolve().parents[2]
SOLUTION = REPO / "solution"
NSIT = SOLUTION / "bin" / "nsit"

LEDGER = Path(".claude/never-say-it-twice/memory.json")
ALWAYS_ON = Path(".claude/rules/never-say-it-twice.md")
FOLDER_RULES = Path(".claude/rules/never-say-it-twice")
ERRORS_LOG = Path(".claude/never-say-it-twice/state/errors.log")


class Run:
    def __init__(self, project: Path, today: str):
        self.project = Path(project)
        self.today = today
        self.sessions: Dict[str, Transcript] = {}
        self.instructions: List[dict] = []
        self.outputs: Dict[str, str] = {}  # step label -> what an nsit step printed
        self.steps: Dict[str, Tuple[bool, str]] = {}  # step label -> (worked, detail)

    def ledger(self) -> dict:
        text = self.read(LEDGER)
        return json.loads(text) if text else {"rules": [], "failures": []}

    def rules(self) -> List[dict]:
        return list(self.ledger().get("rules") or [])

    def read(self, rel) -> Optional[str]:
        path = self.project / rel
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def rel(self, path: str) -> str:
        for root in (str(self.project), os.path.realpath(str(self.project))):
            if path.startswith(root + os.sep):
                return path[len(root) + 1:]
        return path

    def run(self, argv: List[str], env: Optional[dict] = None) -> subprocess.CompletedProcess:
        full_env = dict(os.environ, NSIT_PROJECT_DIR=str(self.project))
        full_env.update(env or {})
        return subprocess.run(argv, cwd=str(self.project), env=full_env, capture_output=True,
                              text=True, timeout=120)

    def git(self, *args: str) -> subprocess.CompletedProcess:
        return self.run(["git", *args])

    def nsit(self, *args: str) -> subprocess.CompletedProcess:
        return self.run([str(NSIT), *args])
