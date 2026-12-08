"""Test-only InstructionsLoaded hook: appends the event, tagged with the runner's session label, to a log.

It is passed through the runner's own --settings file and is never part of the plugin.
"""
import json
import os
import sys

try:
    event = json.loads(sys.stdin.read())
    if isinstance(event, dict):
        event["session"] = os.environ.get("E2E_SESSION")
        with open(sys.argv[1], "a", encoding="utf-8") as log:
            log.write(json.dumps(event) + "\n")
except Exception:  # a logging hook must never disturb the session
    pass
sys.exit(0)
