"""Helpers for behaviour tests: a temporary project and runners for `nsit` and `nsit hook`."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
NSIT = REPO / "solution" / "bin" / "nsit"

# check's secret regex, in Python syntax: the oracle for every file the plugin writes.
CHECK_SECRET_RE = (
    r"sk-(ant-)?[A-Za-z0-9_-]{20,}|(ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
    r"|npm_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@|[Bb]earer [A-Za-z0-9._~+/-]{20,}"
)


class Result:
    def __init__(self, proc: subprocess.CompletedProcess):
        self.code = proc.returncode
        self.out = proc.stdout
        self.err = proc.stderr

    def json(self):
        return json.loads(self.out)

    def __repr__(self):
        return f"Result(code={self.code}, out={self.out!r}, err={self.err!r})"


def base_env(**extra: str) -> dict:
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("CLAUDE_", "NSIT_", "GIT_"))
    }
    env["NSIT_PYTHON"] = sys.executable
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env.update(extra)
    return env


class ProjectTest(unittest.TestCase):
    """Each test gets a fresh git project with a known user.name."""

    git_user = "Ada Lovelace"
    binary = NSIT

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nsit-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "project"
        self.root.mkdir()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True, env=base_env())
        if self.git_user:
            subprocess.run(
                ["git", "-C", str(self.root), "config", "user.name", self.git_user],
                check=True,
                env=base_env(),
            )

    # paths
    @property
    def ledger_path(self) -> Path:
        return self.root / ".claude" / "never-say-it-twice" / "memory.json"

    @property
    def state_dir(self) -> Path:
        return self.root / ".claude" / "never-say-it-twice" / "state"

    @property
    def rule_file(self) -> Path:
        return self.root / ".claude" / "rules" / "never-say-it-twice.md"

    def ledger(self) -> dict:
        return json.loads(self.ledger_path.read_text(encoding="utf-8"))

    def written_files(self):
        """Every file the plugin wrote in the project (git internals excluded)."""
        return [
            p for p in sorted(self.root.rglob("*"))
            if p.is_file() and ".git" not in p.relative_to(self.root).parts[:1]
        ]

    # runners
    def nsit(self, *args: str, cwd: Path | None = None, env: dict | None = None,
             stdin: str = "") -> Result:
        run_env = base_env(NSIT_PROJECT_DIR=str(self.root))
        if env:
            run_env.update(env)
            run_env = {k: v for k, v in run_env.items() if v is not None}
        proc = subprocess.run(
            [str(self.binary), *args],
            cwd=str(cwd or self.root),
            env=run_env,
            input=stdin,
            capture_output=True,
            text=True,
            timeout=30,
        )
        return Result(proc)

    def hook(self, event: str, payload: dict | str | None = None, env: dict | None = None) -> Result:
        if payload is None:
            payload = {}
        if isinstance(payload, dict):
            payload = dict(payload)
            payload.setdefault("session_id", "sess-1")
            payload.setdefault("cwd", str(self.root))
            payload = json.dumps(payload)
        hook_env = {"NSIT_PROJECT_DIR": None, "CLAUDE_PROJECT_DIR": str(self.root)}
        if env:
            hook_env.update(env)
        return self.nsit("hook", event, env=hook_env, stdin=payload)

    def bash_event(self, command: str, session: str = "sess-1", **extra) -> dict:
        tool_input = {"command": command, "description": "Record a rule"}
        tool_input.update(extra)
        return {
            "session_id": session,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": tool_input,
        }
