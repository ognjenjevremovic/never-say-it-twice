"""`nsit check`: the end condition of every active rule, and every stale instruction."""
from __future__ import annotations

from .. import scanner
from ..registry import command
from . import expiry


def run(args, project) -> int:
    lines = expiry.condition_report(project)
    print("End conditions:" if lines else "End conditions: none.")
    for line in lines:
        print(line)
    findings = scanner.scan(project)
    print("Instructions that look stale:" if findings else "Instructions that look stale: none.")
    for f in findings:
        print(scanner.describe(f))
    return 0


def register():
    command("check", "end conditions and stale instructions", lambda p: None, run)
