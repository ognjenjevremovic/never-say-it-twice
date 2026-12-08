"""Table tests for the glob matcher shared by folder scopes and blocked paths."""
from __future__ import annotations

import sys
import unittest

from tests.support import REPO

sys.path.insert(0, str(REPO / "solution" / "lib"))
from nsit.globs import matches, validate  # noqa: E402

CASES = [
    # (glob, path, expected)
    ("src/*.ts", "src/a.ts", True),
    ("src/*.ts", "src/lib/a.ts", False),  # * does not cross /
    ("src/**", "src/a.ts", True),
    ("src/**", "src/lib/deep/a.ts", True),
    ("src/**", "src", False),
    ("src/**", "srcx/a.ts", False),
    ("src/**/*.ts", "src/a.ts", True),  # **/ matches zero folders
    ("src/**/*.ts", "src/x/y/a.ts", True),
    ("src/**/*.ts", "src/x/y/a.js", False),
    ("**/test_*.py", "test_a.py", True),
    ("**/test_*.py", "tests/unit/test_a.py", True),
    ("src/{api,web}/**", "src/api/a.ts", True),
    ("src/{api,web}/**", "src/web/b/c.ts", True),
    ("src/{api,web}/**", "src/cli/a.ts", False),
    ("*.{ts,tsx}", "src/deep/a.tsx", True),
    ("Makefile", "Makefile", True),  # a bare name matches at any depth
    ("Makefile", "tools/Makefile", True),
    ("Makefile", "tools/Makefile.bak", False),
    ("*.md", "docs/guide/intro.md", True),
    (".env*", ".env.local", True),  # dot-files are ordinary names
    ("*.json", "config/.eslintrc.json", True),
    ("config/.*", "config/.npmrc", True),
    ("src/checkout/**", "src/checkout/a.ts", True),
    ("src/checkout/**", "src/checkout-old/a.ts", False),
    ("docs/a?.md", "docs/ab.md", True),
    ("docs/a?.md", "docs/a/.md", False),
    ("src/a+b(1).ts", "src/a+b(1).ts", True),  # regex characters are literal
    ("./src/*.ts", "src/a.ts", True),
    ("src/lib/", "src/lib/a.ts", True),  # a trailing slash means the folder
]


class GlobTest(unittest.TestCase):
    def test_table(self):
        for glob, path, expected in CASES:
            with self.subTest(glob=glob, path=path):
                self.assertIs(matches(path, [glob]), expected)

    def test_any_of_several_globs(self):
        self.assertTrue(matches("b/x.ts", ["a/**", "b/**"]))
        self.assertFalse(matches("c/x.ts", ["a/**", "b/**"]))
        self.assertFalse(matches("a/x.ts", []))

    def test_validate_returns_the_stripped_globs(self):
        self.assertEqual(validate([" src/{api,web}/** ", "*.md"]), ["src/{api,web}/**", "*.md"])

    def test_validate_refuses_globs_that_cannot_be_used(self):
        for glob in ("", " ", "/etc/**", "~/x", "../x", "src/{a,../b}", "src/{a", "src/a}", "a\nb", "a\tb"):
            with self.subTest(glob=glob):
                with self.assertRaises(ValueError):
                    validate([glob])

    def test_leading_dot_slash_on_the_path_is_ignored(self):
        self.assertTrue(matches("./src/a.ts", ["src/*.ts"]))
