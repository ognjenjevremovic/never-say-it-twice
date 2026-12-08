"""Plays a scenario: a fresh project copy, claude sessions and harness steps, then the assertions."""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Union

from .checks import Check, session_finished
from .context import REPO, SOLUTION, Run
from .report import Row
from .stream import Transcript, parse_stream

TEMPLATE = REPO / "e2e" / "template"
LOG_HOOK = REPO / "e2e" / "log_hook.py"
OWNER = ("E2E Owner", "e2e-owner@example.invalid")
# Claude Code variables kept from the caller's environment: where the login lives and which provider.
KEEP_CLAUDE_VARS = {"CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK",
                    "CLAUDE_CODE_USE_VERTEX"}
# Claude runs outside UTC, so the template's hour test fails unless TZ=UTC is set (Learn from failure).
SESSION_TZ = "Asia/Tokyo"


@dataclass
class Claude:
    label: str
    prompt: str


@dataclass
class Shell:
    label: str
    script: str


@dataclass
class Nsit:
    label: str
    args: List[str]


Step = Union[Claude, Shell, Nsit]


@dataclass
class Scenario:
    name: str
    title: str
    steps: List[Step]
    checks: List[Check] = field(default_factory=list)


# "The person accepts every change": ordinary development commands run without asking.
# Never nsit: the plugin must keep approving its own commands, which is what the scenarios test.
ALLOWED_TOOLS = ["Bash(node:*)", "Bash(npm:*)", "Bash(pnpm:*)", "Bash(yarn:*)", "Bash(npx:*)",
                 "Bash(git:*)", "Bash(ls:*)", "Bash(cat:*)", "Bash(make:*)"]


def claude_argv(prompt: str, settings: Path, model: Optional[str]) -> List[str]:
    # --allowedTools takes many values: one comma-joined value, then another flag, so it cannot take the prompt.
    argv = ["claude", "-p", "--output-format", "stream-json", "--verbose",
            "--setting-sources", "project,local", "--plugin-dir", str(SOLUTION),
            "--allowedTools", ",".join(ALLOWED_TOOLS),
            "--permission-mode", "acceptEdits", "--settings", str(settings)]
    if model:
        argv += ["--model", model]
    return argv + [prompt]


def claude_env(base: Dict[str, str], label: str) -> Dict[str, str]:
    env = {k: v for k, v in base.items()
           if not k.startswith("NSIT_") and not (k.startswith("CLAUDE") and k not in KEEP_CLAUDE_VARS)}
    env.update(CLAUDE_CODE_DISABLE_AUTO_MEMORY="1", ENABLE_CLAUDEAI_MCP_SERVERS="false", E2E_SESSION=label,
               TZ=SESSION_TZ)
    return env


def write_settings(logs: Path, log: Path) -> Path:
    command = " ".join(shlex.quote(x) for x in (sys.executable, "-I", str(LOG_HOOK), str(log)))
    settings = logs / "settings.json"
    settings.write_text(json.dumps({"hooks": {"InstructionsLoaded": [
        {"hooks": [{"type": "command", "command": command, "timeout": 10}]}]}}, indent=2))
    return settings


def load_instructions(log: Path, labels_by_session: Dict[str, str]) -> List[dict]:
    events = []
    for line in log.read_text(encoding="utf-8").splitlines() if log.is_file() else []:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or not isinstance(event.get("file_path"), str):
            continue
        if not event.get("session"):
            session_id = event.get("session_id")
            event["session"] = labels_by_session.get(session_id) if isinstance(session_id, str) else None
        events.append(event)
    return events


def setup_project(root: Path) -> Path:
    project = root / "project"
    shutil.copytree(str(TEMPLATE), str(project))
    for args in (["init", "-q", "-b", "main"], ["config", "user.name", OWNER[0]],
                 ["config", "user.email", OWNER[1]], ["config", "commit.gpgsign", "false"],
                 ["add", "-A"], ["commit", "-q", "-m", "Demo shop"]):
        subprocess.run(["git", *args], cwd=str(project), check=True, capture_output=True)
    return project


def harness_env() -> Dict[str, str]:
    return {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "NSIT_", "GIT_"))}


def implicit_checks(scenario: Scenario) -> List[Check]:
    """A check that each step itself worked, placed before that step's own checks."""
    out: List[Check] = []
    for step in scenario.steps:
        if isinstance(step, Claude):
            out.append(Check(f"{step.label} finished", session_finished(step.label), after=step.label))
        elif isinstance(step, Shell):
            out.append(Check(f"{step.label} harness step succeeded", _step_ok(step.label), after=step.label))
    return out


def _step_ok(label: str):
    def check(run: Run):
        ok, detail = run.steps.get(label, (False, "did not run"))
        return ok, detail
    return check


class Player:
    def __init__(self, scenario: Scenario, model: Optional[str], timeout: int, log=None):
        self.scenario = scenario
        self.model = model
        self.timeout = timeout
        self.log = log
        self.run: Optional[Run] = None
        self.rows: List[Row] = []  # the rows so far, kept when a later step raises
        self.at = "setup"  # the step being played, for a crash row's When

    def say(self, text: str) -> None:
        print(f"[{self.scenario.name}] {text}", file=self.log or sys.stderr, flush=True)

    def play(self, root: Path, today: str) -> List[Row]:
        project = setup_project(root)
        logs = root / "logs"
        logs.mkdir()
        instructions = logs / "instructions.jsonl"
        settings = write_settings(logs, instructions)
        run = self.run = Run(project, today)
        checks = implicit_checks(self.scenario) + list(self.scenario.checks)
        for step in self.scenario.steps:
            self.at = step.label
            self.do(step, run, logs, settings)
            run.instructions = load_instructions(
                instructions, {t.session_id: label for label, t in run.sessions.items() if t.session_id})
            self.rows += evaluate(run, [c for c in checks if c.after == step.label], step.label)
        self.at = "end"
        self.rows += evaluate(run, [c for c in checks if c.after is None], "end")
        return self.rows

    def do(self, step: Step, run: Run, logs: Path, settings: Path) -> None:
        if isinstance(step, Claude):
            self.say(f"{step.label}: claude -p {step.prompt!r}")
            started = time.time()
            stream = logs / f"{step.label}.stream.jsonl"
            with stream.open("w") as out, (logs / f"{step.label}.stderr.txt").open("w") as err:
                try:
                    subprocess.run(claude_argv(step.prompt, settings, self.model), cwd=str(run.project),
                                   env=claude_env(dict(os.environ), step.label), stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=err, timeout=self.timeout)
                except subprocess.TimeoutExpired:
                    self.say(f"{step.label}: timed out after {self.timeout}s")
            t = parse_stream(stream.read_text(encoding="utf-8"))
            t.seconds = time.time() - started
            run.sessions[step.label] = t
            self.say(f"{step.label}: {'done' if t.finished else 'NOT finished'} in {t.seconds:.0f}s, "
                     f"${t.cost_usd:.2f}, {len(t.tool_calls)} tool calls")
        elif isinstance(step, Shell):
            self.say(f"{step.label}: sh -c {step.script!r}")
            proc = subprocess.run(["sh", "-c", step.script], cwd=str(run.project), env=harness_env(),
                                  capture_output=True, text=True, timeout=120)
            out = (proc.stdout + proc.stderr).strip()
            run.steps[step.label] = (proc.returncode == 0, f"exit {proc.returncode}: {out[-200:]}")
        elif isinstance(step, Nsit):
            self.say(f"{step.label}: nsit {' '.join(step.args)}")
            proc = run.nsit(*step.args)
            run.outputs[step.label] = proc.stdout + proc.stderr
            run.steps[step.label] = (True, f"exit {proc.returncode}")


def evaluate(run: Run, checks: List[Check], when: str) -> List[Row]:
    rows = []
    for check in checks:
        try:
            ok, detail = check.fn(run)
        except Exception as exc:  # an assertion that crashes is a failed assertion, not a crashed runner
            ok, detail = False, f"assertion raised {type(exc).__name__}: {exc}"
        rows.append(Row(when, check.name, bool(ok), detail))
    return rows


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_root(name: str, tmp_root: Optional[Path] = None) -> Path:
    return Path(tempfile.mkdtemp(prefix=f"nsit-e2e-{name}-", dir=None if tmp_root is None else str(tmp_root))).resolve()


def describe(scenario: Scenario, model: Optional[str]) -> str:
    """The plan of one scenario, as --dry-run prints it."""
    settings = Path("<tmp>/logs/settings.json")
    env = ("env -u CLAUDE_CODE_PLUGIN_DIRS CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 "
           f"ENABLE_CLAUDEAI_MCP_SERVERS=false E2E_SESSION=<label> TZ={SESSION_TZ}")
    lines = [f"== {scenario.name}: {scenario.title}",
             f"  setup: copy {TEMPLATE.relative_to(REPO)} to <tmp>/project; git init -b main; commit",
             f"  claude runs in <tmp>/project as: {env} \\", "      claude ... (below)"]
    for step in scenario.steps:
        if isinstance(step, Claude):
            argv = claude_argv(step.prompt, settings, model)
            lines.append(f"  {step.label}: {' '.join(shlex.quote(a) for a in argv)}")
        elif isinstance(step, Shell):
            lines.append(f"  {step.label}: sh -c {shlex.quote(step.script)}")
        else:
            lines.append(f"  {step.label}: nsit {' '.join(shlex.quote(a) for a in step.args)}")
    lines.append("  assertions:")
    order = {step.label: i for i, step in enumerate(scenario.steps)}
    checks = implicit_checks(scenario) + list(scenario.checks)
    for check in sorted(checks, key=lambda c: order.get(c.after or "", len(order))):
        lines.append(f"    [{check.after or 'end'}] {check.name}")
    return "\n".join(lines) + "\n"
