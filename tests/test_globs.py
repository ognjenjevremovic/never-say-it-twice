"""Table tests for the glob matcher, through its public functions (a pure-logic module)."""
from __future__ import annotations

import sys
import unittest

from tests.support import REPO

sys.path.insert(0, str(REPO / "solution" / "lib"))

from nsit import globs  # noqa: E402

# (glob, path, matches?)
CASES = [
    # `*` stays inside one folder
    ("src/*.ts", "src/a.ts", True),
    ("src/*.ts", "src/api/a.ts", False),
    ("src/*", "src/a.ts", True),
    # `**` crosses folders; `**/` also matches zero folders
    ("src/api/**", "src/api/a.ts", True),
    ("src/api/**", "src/api/v1/deep/a.ts", True),
    ("src/api/**", "src/apix/a.ts", False),
    ("src/api/**", "lib/src/api/a.ts", False),
    ("src/**/test_*.py", "src/test_a.py", True),
    ("src/**/test_*.py", "src/x/y/test_a.py", True),
    ("src/**/test_*.py", "src/x/y/a_test.py", False),
    ("**/*.sql", "migrations/0001.sql", True),
    ("**/*.sql", "top.sql", True),
    # braces
    ("src/{api,web}/**", "src/web/index.ts", True),
    ("src/{api,web}/**", "src/cli/index.ts", False),
    ("*.{ts,tsx}", "src/ui/Button.tsx", True),
    ("*.{ts,tsx}", "src/ui/Button.jsx", False),
    # a pattern without `/` matches at any depth
    ("Makefile", "Makefile", True),
    ("Makefile", "tools/Makefile", True),
    ("Makefile", "Makefile.bak", False),
    ("*.md", "docs/guide/intro.md", True),
    # dot-files
    (".github/**", ".github/workflows/ci.yml", True),
    (".env*", "config/.env.local", True),
    ("*.yml", ".github/workflows/ci.yml", True),
    ("docs/*", "docs/.nojekyll", True),
    # `?` is one character, never `/`
    ("src/?.ts", "src/a.ts", True),
    ("src/?.ts", "src/ab.ts", False),
    # a trailing `/` names a whole folder
    ("src/api/", "src/api/v1/a.ts", True),
    # paths are compared relative to the root, with `./` ignored
    ("./src/*.ts", "src/a.ts", True),
    ("src/*.ts", "./src/a.ts", True),
    ("src/api/**", "src//api/a.ts", True),
    ("src/api/**", "src/x/../api/a.ts", True),
    ("src/api/**", "src/api/../web/a.ts", False),
]


class GlobMatchTest(unittest.TestCase):
    def test_table(self):
        for glob, path, expected in CASES:
            with self.subTest(glob=glob, path=path):
                self.assertIs(globs.matches(path, [glob]), expected)

    def test_any_glob_in_the_list_matches(self):
        self.assertTrue(globs.matches("lib/a.py", ["src/**", "lib/**"]))
        self.assertFalse(globs.matches("bin/a.py", ["src/**", "lib/**"]))
        self.assertFalse(globs.matches("src/a.py", []))


class GlobParseTest(unittest.TestCase):
    def test_splits_trims_and_drops_duplicates(self):
        self.assertEqual(globs.parse(" src/api/** , docs/*.md,src/api/**"), ["src/api/**", "docs/*.md"])

    def test_rejects_bad_globs(self):
        for bad in ("", " , ", "/etc/*", "../other/**", "src/../../x", "src/{api,web/**", "src/api}/x",
                    "~/x"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    globs.parse(bad)


class GlobValidateTest(unittest.TestCase):
    """`validate` is the one check for every stored glob (folder rules here, blocked paths in ISSUE-04)."""

    def test_returns_the_cleaned_globs(self):
        self.assertEqual(globs.validate([" src/api/** ", "*.{ts,tsx}"]), ["src/api/**", "*.{ts,tsx}"])

    def test_bounds_the_cost_of_a_glob(self):
        bad = {
            "longer than 200 characters": "src/" + "a" * 197,
            "more than 10 brace alternatives": "src/{a,b,c,d}/{e,f,g}/**",
            "more than 8 `**`": "/".join(["**"] * 9) + "/x",
        }
        for why, glob in bad.items():
            with self.subTest(why=why):
                with self.assertRaises(ValueError) as caught:
                    globs.validate([glob])
                self.assertTrue(str(caught.exception))
        globs.validate(["src/" + "a" * 196])
        globs.validate(["src/{a,b,c,d,e}/{x,y}/**"])
        globs.validate(["/".join(["**"] * 8) + "/x"])

    def test_rejects_unsafe_globs_with_a_reason(self):
        for bad in ("/etc/*", "../x/**", "src/{a", "src/a\n", "dist/assets/index-4f9a8b2c7d1e6f3a9b0c5d2e8f7a1b3c.js"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    globs.validate([bad.replace("\\n", "\n")])

    def test_the_costliest_valid_glob_matches_quickly(self):
        import time

        glob = "**/a/**/a/**/a/**/a/**/a/**/a/**/a/**/b"
        path = "a/" * 100 + "c"
        start = time.perf_counter()
        self.assertFalse(globs.matches(path, [glob]))
        self.assertFalse(globs.matches("a/" * 100 + "y", ["**/**/**/**/**/**/**/**/x"]))
        self.assertLess(time.perf_counter() - start, 1.0)


if __name__ == "__main__":
    unittest.main()
