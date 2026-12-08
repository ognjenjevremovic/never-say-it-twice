"""Entry point for `bin/nsit`."""
from __future__ import annotations

import sys


def main(argv: list) -> int:
    if argv[:1] == ["hook"]:
        from . import dispatch

        return dispatch.run(argv[1] if len(argv) > 1 else "", sys.stdin)
    from . import cli

    return cli.run(argv)
