"""Table tests for similarity, through its public functions (a pure-logic module)."""
from __future__ import annotations

import sys
import unittest

from tests.support import REPO

sys.path.insert(0, str(REPO / "solution" / "lib"))

from nsit import similarity  # noqa: E402

DUPLICATE, RELATED, NEITHER = "duplicate", "related", "neither"

# (a, b, expected): a duplicate is also related; "related" here means related and not a duplicate.
CASES = [
    ("Use npm", "Use pnpm, not npm", RELATED),
    ("Use pnpm to install packages", "Always use pnpm to install packages.", DUPLICATE),
    ("Write tests next to the code they cover", "Keep the CSS in one stylesheet per page", NEITHER),
    ("Use pnpm", "use PNPM!", DUPLICATE),
    ("Use pnpm, not yarn", "Use yarn for everything", RELATED),
    ("Use npm", "Prefer yarn", NEITHER),
    ("Use bun for scripts", "Use npm", RELATED),
    ("Run the tests with jest", "Tests use vitest", RELATED),
    ("Indent with tabs", "Indent with two spaces", RELATED),
    ("Use single quotes in strings", "Prefer double quotes", RELATED),
    ("Use single files", "Prefer double checks", NEITHER),
    ("Install with pip", "Install with poetry", RELATED),
    ("Install with pip", "Manage dependencies with poetry", NEITHER),  # no token in common
    ("The API is REST", "Expose the API over GraphQL", RELATED),
    ("Write function components", "Class components are fine for legacy screens", RELATED),
    ("Name branches after the ticket", "Squash commits before merging", NEITHER),
    ("Run `npm run build` before pushing", "Run `npm run build` before you push", RELATED),
    ("Deploy only from main", "Deploy only from the main branch", RELATED),
    ("Run the linter before every commit", "Run the linter before each commit, please", DUPLICATE),
    ("Customers are called members", "Members get a discount on Fridays", NEITHER),
    ("Keep migrations in db/migrations", "Never edit applied migrations in db/migrations", RELATED),
    ("Use tabs", "Use tabs", DUPLICATE),
]


def verdict(a: str, b: str) -> str:
    if similarity.duplicate(a, b):
        return DUPLICATE
    return RELATED if similarity.related(a, b) else NEITHER


class SimilarityTableTest(unittest.TestCase):
    def test_pairs(self):
        self.assertGreaterEqual(len(CASES), 15)
        for a, b, expected in CASES:
            with self.subTest(a=a, b=b):
                self.assertEqual(verdict(a, b), expected)
                self.assertEqual(verdict(b, a), expected, "the scores are symmetric")

    def test_a_duplicate_is_related(self):
        for a, b, expected in CASES:
            if expected == DUPLICATE:
                with self.subTest(a=a, b=b):
                    self.assertTrue(similarity.related(a, b))


class NormaliseTest(unittest.TestCase):
    CASES = [
        ("Use pnpm, not npm!", ["use", "pnpm", "not", "npm"]),
        ("Run `npm run build` first.", ["run", "npm run build", "first"]),
        ("Keep src/api_v2/index.ts and ./bin/x-y tidy", ["keep", "src/api_v2/index.ts", "./bin/x-y", "tidy"]),
        ("The tests are in the folder", ["tests", "folder"]),
        ("Don't use yarn.", ["dont", "use", "yarn"]),
        ("", []),
    ]

    def test_normalise(self):
        for text, tokens in self.CASES:
            with self.subTest(text=text):
                self.assertEqual(similarity.normalise(text), tokens)


if __name__ == "__main__":
    unittest.main()
