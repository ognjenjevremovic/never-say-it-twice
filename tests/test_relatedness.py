from __future__ import annotations

import sys
import unittest

from tests.support import NSIT, REPO

sys.path.insert(0, str(REPO / "solution" / "lib"))
from nsit.related import is_plugin_call, related  # noqa: E402

TABLE = [
    ("npm test", "pnpm test", True),
    ("pytest", "python -m pytest tests", True),
    ("make build", "make -C app build", True),
    ("ls x", "ls y", False),
    ("npm test", "pnpm lint", False),
    ("node a/server.js", "node dist/server.js", True),
    ("npm run build", "yarn build", True),
    ("CI=1 npm test", "pnpm test --watch=false", True),
    ("python3 manage.py migrate", "uv run manage.py migrate", True),
    ("npx jest", "bunx jest --ci", True),
    ("./scripts/deploy.sh", "sh scripts/deploy.sh --dry-run", True),
    ("cat package.json", "cat package.json", False),
    ("git status", "git status --short", False),
    ("pytest", "git diff pytest.ini", False),
    ("npm test", "rm -rf node_modules", False),
    ("npm run", "pnpm exec", False),
    ("cargo test", "cargo test", False),
    ("nsit learn 'x' --why 'y'", "nsit learn 'x' --why 'z'", False),
]


class RelatednessTest(unittest.TestCase):
    def test_table(self):
        for failed, worked, expected in TABLE:
            with self.subTest(failed=failed, worked=worked):
                self.assertIs(related(failed, worked), expected)

    def test_plugin_calls_are_recognised_bare_and_rewritten(self):
        rewritten = (f"NSIT_SESSION_ID='sess 1' NSIT_PROJECT_DIR='/tmp/a b' '{NSIT}' "
                     "learn 'Use pnpm' --why 'npm failed'")
        for command in ("nsit list", "  nsit remember 'a' --why b", rewritten,
                        f"NSIT_SESSION_ID= {NSIT} list", "FOO='unclosed nsit list"):
            with self.subTest(command=command):
                self.assertIs(is_plugin_call(command), command != "FOO='unclosed nsit list")
        for command in ("npm test", "echo nsit list", "nsitx list", ""):
            with self.subTest(command=command):
                self.assertFalse(is_plugin_call(command))
