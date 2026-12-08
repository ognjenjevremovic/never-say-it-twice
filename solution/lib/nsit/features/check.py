"""`nsit check`: the end condition of every active rule, and every stale instruction."""
from __future__ import annotations

from ..registry import command
from . import expiry


def run(args, project) -> int:
    lines = expiry.condition_report(project)
    print("End conditions:" if lines else "End conditions: none.")
    for line in lines:
        print(line)
    return 0


def register():
    command("check", "end conditions and stale instructions", lambda p: None, run)
