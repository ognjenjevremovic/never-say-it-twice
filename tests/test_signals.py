from __future__ import annotations

import sys
import unittest

from tests.support import REPO

sys.path.insert(0, str(REPO / "solution" / "lib"))
from nsit import signals  # noqa: E402

D, R, DR, NONE = (True, False), (False, True), (True, True), (False, False)

TABLE = [
    # decisions
    ("From now on use pnpm.", D),
    ("going forward, tests live next to the code", D),
    ("From here on we squash nothing", D),
    ("Always run the linter before committing", D),
    ("Never touch the generated folder", D),
    ("Don't ever push to main", D),
    ("don’t ever push to main", D),
    ("Do not ever edit the lockfile by hand", D),
    ("We decided to drop Python 3.8", D),
    ("we agreed on tabs", D),
    ("Let's agree: one commit per slice", D),
    ("We use pnpm here", D),
    ("we don't use default exports", D),
    ("Remember that the API is versioned", D),
    ("remember to update the changelog", D),
    ("Use vitest instead of jest", D),
    ("Write plain SQL rather than the ORM", D),
    ("Stop using console.log for debugging", D),
    ("stop running the e2e suite locally", D),
    ("No more default exports", D),
    ("Keep the feature flag until the release ships", D),
    ("For now, skip the flaky test", D),
    ("Leave the legacy folder alone", D),
    ("Make sure to run migrations first", D),
    ("make sure you always add a test", D),
    ("The rule is: no network calls in tests", D),
    ("Prefer composition over inheritance", D),
    # repeats
    ("I told you to use pnpm", R),
    ("Run it again", R),
    ("How many times do I have to say it", R),
    ("You keep forgetting the changelog", R),
    ("You're still using npm", R),
    ("As I said, the build is in dist", R),
    ("Again: never edit the lockfile", DR),
    # negatives
    ("Fix the login bug", NONE),
    ("Should we always use pnpm?", NONE),
    ("Do we use pnpm here?", NONE),
    ("Why does `never` appear in this function?", NONE),
    ("Rename `neverCalled()` to `unused()`", NONE),
    ("The test fails with `Error: always expected a string`", NONE),
    ("```\nalways_true = True  # never mind\n```\nwhat does this print", NONE),
    ("/review from now on", NONE),
    ("  /commit always", NONE),
    ("The bus untilted sideways; alwaysOn is a flag", NONE),
    ("", NONE),
    # mixed: a question beside a statement
    ("From now on use pnpm. Is that clear?", D),
]


class SignalsTableTest(unittest.TestCase):
    def test_table(self):
        self.assertGreaterEqual(len(TABLE), 20)
        for prompt, (decision, repeat) in TABLE:
            with self.subTest(prompt=prompt):
                self.assertEqual(signals.read(prompt), {"decision": decision, "repeat": repeat})

    def test_non_text_reads_as_nothing(self):
        self.assertEqual(signals.read(None), {"decision": False, "repeat": False})


if __name__ == "__main__":
    unittest.main()
