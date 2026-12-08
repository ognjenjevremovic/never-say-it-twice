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
    ("Use npm", "Prefer yarn", RELATED),  # both about the package manager in general
    ("Use bun for scripts", "Use npm", RELATED),
    ("Run the tests with jest", "Tests use vitest", RELATED),
    ("Indent with tabs", "Indent with two spaces", RELATED),
    ("Use single quotes in strings", "Prefer double quotes", RELATED),
    ("Use single files", "Prefer double checks", NEITHER),
    ("Install with pip", "Install with poetry", RELATED),
    ("Install with pip", "Manage dependencies with poetry", RELATED),  # both about dependencies
    ("The API is REST", "Expose the API over GraphQL", RELATED),
    ("Write function components", "Class components are fine for legacy screens", RELATED),
    ("Name branches after the ticket", "Squash commits before merging", NEITHER),
    ("Run `npm run build` before pushing", "Run `npm run build` before you push", RELATED),
    ("Deploy only from main", "Deploy only from the main branch", RELATED),
    ("Run the linter before every commit", "Run the linter before each commit, please", DUPLICATE),
    ("Customers are called members", "Members get a discount on Fridays", NEITHER),
    ("Keep migrations in db/migrations", "Never edit applied migrations in db/migrations", RELATED),
    ("Use tabs", "Use tabs", DUPLICATE),
    # A reversal is related, never a duplicate: same words, other direction (REVIEW-06 C1).
    ("Mock the database in unit tests", "Do not mock the database in unit tests", RELATED),
    ("Always rebase feature branches on main before merging",
     "Never rebase feature branches on main before merging", RELATED),
    ("Use semicolons in TypeScript files", "Never use semicolons in TypeScript files", RELATED),
    ("Use pnpm, not npm", "Use npm, not pnpm", RELATED),
    ("Use pnpm instead of npm", "Use npm instead of pnpm", RELATED),
    ("Install packages with pnpm rather than npm", "Install packages with npm rather than pnpm", RELATED),
    ("Prefer pnpm over npm", "Prefer npm over pnpm", RELATED),
    ("Don't commit generated files to the repo", "Commit generated files to the repo", RELATED),
    ("No semicolons in the TypeScript sources", "Semicolons in the TypeScript sources", RELATED),
    ("Do not mock the database in unit tests", "Never mock the database in the unit tests", DUPLICATE),
    # No refusal from incidental overlap: generic verbs, negations and family words alone (REVIEW-06 I1).
    ("Use pnpm, not npm", "Use ruff, not flake8", NEITHER),
    ("Use pnpm, not npm", "Use unittest, not pytest", NEITHER),
    ("Never commit to main", "Never commit secrets", NEITHER),
    ("Keep the rest of the config unchanged", "Keep the API on GraphQL", NEITHER),
    ("Leave checkout alone", "Leave shared alone", NEITHER),
    ("Use pnpm, not npm", "Do not try the plugin in this repo; use ./try-plugin on another project.", NEITHER),
    ("Use pnpm, not yarn", "Yarn is the name of our build cat", NEITHER),
    ("Use npm for the docs site", "Run the tests with jest", NEITHER),
    ("Add pnpm to the toolchain", "Make sure jest runs", NEITHER),
    ("Install packages with `pnpm install`", "Use npm", RELATED),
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
        ("Don't use yarn.", ["not", "use", "yarn"]),
        ("Use pnpm instead of npm, rather than yarn", ["use", "pnpm", "not", "npm", "not", "yarn"]),
        ("Prefer pnpm over npm", ["prefer", "pnpm", "not", "npm"]),
        ("Expose the API over GraphQL", ["expose", "api", "over", "graphql"]),
        ("", []),
    ]

    def test_normalise(self):
        for text, tokens in self.CASES:
            with self.subTest(text=text):
                self.assertEqual(similarity.normalise(text), tokens)


if __name__ == "__main__":
    unittest.main()
