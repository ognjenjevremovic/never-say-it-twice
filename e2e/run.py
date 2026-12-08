#!/usr/bin/env python3
"""Plays the ISSUE-08 end-to-end scenarios with real Claude Code. Opt-in: it costs Claude usage.

    e2e/run.py --dry-run              print every scenario's plan; calls nothing
    e2e/run.py remember               run one scenario (several names allowed; none means all)
    e2e/run.py remember --keep        keep the temporary project copy and the session streams
    e2e/run.py remember --tmp-root D  make the temporary project copy inside folder D

Prints a PASS/FAIL table per scenario and appends it to e2e/results/<UTC date>-<scenario>.md.
Exits 1 when any assertion fails, 2 on a usage error.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

from nsit_e2e import play, report
from nsit_e2e.context import REPO
from nsit_e2e.scenarios import SCENARIOS

BY_NAME = {s.name: s for s in SCENARIOS}


def parse(argv):
    parser = argparse.ArgumentParser(prog="e2e/run.py", description=__doc__.split("\n")[0])
    parser.add_argument("scenarios", nargs="*", metavar="SCENARIO",
                        help=f"which to run (default: all): {', '.join(BY_NAME)}")
    parser.add_argument("--model", help="passed to claude --model (default: Claude Code's default)")
    parser.add_argument("--keep", action="store_true", help="keep the temporary project copy and logs")
    parser.add_argument("--dry-run", action="store_true", help="print the plan; call nothing")
    parser.add_argument("--timeout", type=int, default=900, help="seconds per claude session (default 900)")
    parser.add_argument("--results-dir", type=Path, default=REPO / "e2e" / "results",
                        help="where the dated results files go (default e2e/results)")
    parser.add_argument("--tmp-root", type=Path, default=Path(tempfile.gettempdir()),
                        help="existing folder the temporary project copy goes in (default: the system temp folder)")
    args = parser.parse_args(argv)
    if not args.tmp_root.is_dir():
        parser.error(f"--tmp-root {args.tmp_root} is not an existing folder")
    unknown = [n for n in args.scenarios if n not in BY_NAME]
    if unknown:
        parser.error(f"unknown scenario {', '.join(unknown)}; choose from {', '.join(BY_NAME)}")
    return args


def version(argv) -> str:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=30).stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def run_one(scenario: play.Scenario, args) -> bool:
    started = play.utc_now()
    root = play.new_root(scenario.name, args.tmp_root)
    player = play.Player(scenario, args.model, args.timeout)
    try:
        rows = player.play(root, started.strftime("%Y-%m-%d"))
    except Exception as exc:  # one scenario's crash is its own failure, never the end of the batch
        traceback.print_exc(file=sys.stderr)
        rows = player.rows + [report.Row(player.at, "scenario ran to the end", False,
                                         f"{type(exc).__name__}: {exc}")]
    finally:
        if not args.keep:
            shutil.rmtree(str(root), ignore_errors=True)
    passed = sum(r.passed for r in rows)
    sessions = "; ".join(f"{label} {'ok' if t.finished else 'NOT finished'} {t.seconds:.0f}s ${t.cost_usd:.2f}"
                         for label, t in (player.run.sessions if player.run else {}).items()) or "none"
    head = (f"## {scenario.title} ({scenario.name}), {started.strftime('%Y-%m-%dT%H:%M:%SZ')}\n\n"
            f"- Result: {passed}/{len(rows)} assertions passed\n"
            f"- Model: {args.model or 'Claude Code default'}; {version(['claude', '--version'])}\n"
            f"- Plugin: {version(['git', '-C', str(REPO), 'rev-parse', '--short', 'HEAD'])}\n"
            f"- Sessions: {sessions}\n"
            f"- Project copy: {'kept at ' + str(root) if args.keep else 'deleted'}\n\n")
    text = head + report.table(rows)
    print(text)
    path = report.append(args.results_dir, scenario.name, started.strftime("%Y-%m-%d"), text)
    print(f"Appended to {path}\n")
    return passed == len(rows)


def main(argv=None) -> int:
    args = parse(sys.argv[1:] if argv is None else argv)
    chosen = [BY_NAME[n] for n in args.scenarios] or SCENARIOS
    if args.dry_run:
        for scenario in chosen:
            print(play.describe(scenario, args.model))
        return 0
    needs_claude = any(isinstance(st, play.Claude) for s in chosen for st in s.steps)
    if needs_claude and shutil.which("claude") is None:
        print("e2e/run.py: claude is not on PATH; install Claude Code or use --dry-run", file=sys.stderr)
        return 2
    results = [run_one(s, args) for s in chosen]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
