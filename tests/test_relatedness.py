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
    # Shell operators, redirections and pipeline tails are never shared words.
    ("npm test 2>&1 | tail -20", "cargo clippy 2>&1 | tail -20", False),
    ("npm test > out.log", "make lint > out.log", False),
    ("npm test && echo ok", "go vet && echo ok", False),
    ("npm test; echo done", "go vet; echo done", False),
    ("npm test || true", "go vet || true", False),
    ("npm test 2>/dev/null", "go vet 2>/dev/null", False),
    ("npm test >>build.log 2>&1", "go vet >>build.log 2>&1", False),
    # Only the first command that does real work is compared, also behind `cd dir &&`.
    ("npm test", "cd app && pnpm test", True),
    ("cd app && npm test", "cd app && pnpm test", True),
    ("npm test 2>&1 | tail -5", "pnpm test", True),
    ("npm test && npm run lint", "pnpm lint", False),
    ("cd app && ls", "cd app && cat x", False),
    # With no significant token left, the commands are compared without leading environment assignments.
    ("node --test", "TZ=UTC node --test", True),
    ("TZ=UTC node --test", "node --test", True),
    ("node --test", "TZ=UTC node --check", False),
    ("node --test", "node --test --watch", False),
    # A package script `name:variant` is related to `name`.
    ("npm test", "npm run test:ci", True),
    ("npm run build:prod", "pnpm build", True),
    ("npm test", "npm run lint:ci", False),
]


class RelatednessTest(unittest.TestCase):
    def test_table(self):
        for failed, worked, expected in TABLE:
            with self.subTest(failed=failed, worked=worked):
                self.assertIs(related(failed, worked), expected)

    def test_only_the_plugins_own_approved_commands_are_plugin_calls(self):
        rewritten = (f"NSIT_SESSION_ID='sess 1' NSIT_PROJECT_DIR='/tmp/a b' '{NSIT}' "
                     "learn 'Use pnpm' --why 'npm failed'")
        for command in ("nsit list", "  nsit remember 'a' --why b", rewritten,
                        f"NSIT_SESSION_ID='' NSIT_PROJECT_DIR=/p {NSIT} list"):
            with self.subTest(command=command):
                self.assertTrue(is_plugin_call(command))
        for command in ("npm test", "echo nsit list", "nsitx list", "", "FOO='unclosed nsit list",
                        "nsit list && npm test", "nsit list; make deploy", "nsit list | sh",
                        rewritten + " && npm test", f"NSIT_SESSION_ID= {NSIT} list",
                        "NSIT_SESSION_ID=s NSIT_PROJECT_DIR=/p /elsewhere/bin/nsit list"):
            with self.subTest(command=command):
                self.assertFalse(is_plugin_call(command))
