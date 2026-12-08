"""Entry point for `bin/nsit`."""
from __future__ import annotations

import os
import sys


def _utf8_io(argv: list) -> list:
    """Speak UTF-8 whatever the locale says: arguments, stdout and stderr (hooks read stdin as UTF-8)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    # Arguments were decoded with the locale's encoding; recover their bytes and read them as UTF-8.
    return [os.fsencode(arg).decode("utf-8", "replace") for arg in argv]


def main(argv: list) -> int:
    argv = _utf8_io(argv)
    if argv[:1] == ["hook"]:
        from . import dispatch

        return dispatch.run(argv[1] if len(argv) > 1 else "", sys.stdin.buffer)
    from . import cli

    return cli.run(argv)
