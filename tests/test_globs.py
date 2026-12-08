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


if __name__ == "__main__":
    unittest.main()
