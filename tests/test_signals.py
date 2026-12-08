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
    # questions never read as decisions, even with a dot or a file name in them
    ("Should we always pin v1.2?", NONE),
    ("Do we always need to rebuild after editing setup.py?", NONE),
    ("Is package.json always regenerated?", NONE),
    ("Why does the build never finish on node 18.x?", NONE),
    ("What do we use instead of jest", NONE),
    ("how do we always end up here", NONE),
    ("Which branch do we use for releases", NONE),
    ("Could you never mind that", NONE),
    ("Does the lockfile ever change", NONE),
    ("Are we still using npm?", R),
    # a decision with a dot inside it is still one sentence
    ("Never edit config.yaml by hand.", D),
    ("Always run make test.v2 first", D),
    # repeats fire in questions too
    ("How many times do I have to tell you?", R),
    ("Why are you still using npm?", R),
    ("I told you, didn't I?", R),
    ("why do you keep using npm?", R),
    # a decision followed by a tag question is a decision
    ("we use pnpm now, right?", D),
    ("From now on use pnpm, ok?", D),
    ("Never edit config.yaml, right?", D),
    ("We decided on tabs, didn't we?", D),
    ("Should we always use tabs, right?", NONE),
    # ordinary task prompts (REVIEW-10 I2): `until`, `instead of` and `for now` in a task sentence say nothing
    ("Fix the login bug; it always fails on Safari.", D),
    ("Run the tests until they pass.", NONE),
    ("Refactor total.mjs for now, we can clean up later.", NONE),
    ("Use map instead of a for loop here.", D),  # reads like "Use pnpm instead of npm here": nudge, no gate
    ("Write a test that the API never returns 500 on bad input.", D),
    ("Please keep going until the tests are green.", NONE),
    # decisions with an end or a place still get the nudge (REVIEW-11 N2)
    ("Keep the feature flag off until the migration is done.", D),
    ("Use the staging DB until the new cluster works.", D),
    ("Don't touch billing.py until the audit is finished.", D),
    ("Use pnpm instead of npm here.", D),
    ("Use Vitest instead of Jest in this project.", D),
    ("In this repo, use tabs instead of spaces.", D),
    ("Use config.ts instead of .env files.", D),
    ("Keep the debug flag on until the release ships.", D),
    ("Until the PR is merged, keep the old API.", D),
]

# Strong phrases arm the Stop gate; every other decision signal only gets the nudge.
STRONG = [
    ("From now on use pnpm.", True),
    ("going forward, tests live next to the code", True),
    ("From here on we squash nothing", True),
    ("We decided to drop Python 3.8", True),
    ("we agreed on tabs", True),
    ("Let's agree: one commit per slice", True),
    ("The rule is: no network calls in tests", True),
    ("Remember that the API is versioned", True),
    ("remember to update the changelog", True),
    ("Don't ever push to main", True),
    ("Do not ever edit the lockfile by hand", True),
    ("Stop using console.log for debugging", True),
    ("stop doing that", True),
    ("stop running the e2e suite locally", True),
    ("No more default exports", True),
    ("Always run the linter before committing", True),
    ("Never touch the generated folder", True),
    ("Please never commit to main.", True),
    ("We always squash merge.", True),
    ("you never run migrations by hand", True),
    ("In tests, never mock the database.", True),
    ("Fix the login bug; it always fails on Safari.", False),
    ("Run the tests until they pass.", False),
    ("Refactor total.mjs for now, we can clean up later.", False),
    ("Use map instead of a for loop here.", False),
    ("Write a test that the API never returns 500 on bad input.", False),
    ("Please keep going until the tests are green.", False),
    ("We use pnpm here", False),
    ("Use vitest instead of jest", False),
    ("Keep the feature flag until the release ships", False),
    ("For now, skip the flaky test", False),
    ("Make sure to run migrations first", False),
    ("Never mind, it works.", False),
    ("Should we always use pnpm?", False),
    ("Again: never edit the lockfile", True),
    ("Run it again", False),
    ("Keep the feature flag off until the migration is done.", False),
    ("Use pnpm instead of npm here.", False),
    # complaints and reports, not orders (REVIEW-11 N7)
    ("You always break the build when you touch this.", False),
    ("You never forget the changelog, thanks.", False),
    ("We never got the email from the API.", False),
    ("We always used yarn before the migration.", False),
    ("No more than 3 retries in this loop please.", False),
    ("We never commit to main.", True),
    ("You always run the linter first.", True),
    ("We never need a lockfile bump for docs.", True),
    ("No more default exports.", True),
]


class SignalsTableTest(unittest.TestCase):
    def test_table(self):
        self.assertGreaterEqual(len(TABLE), 20)
        for prompt, (decision, repeat) in TABLE:
            with self.subTest(prompt=prompt):
                found = signals.read(prompt)
                self.assertEqual((found["decision"], found["repeat"]), (decision, repeat))

    def test_strong_table(self):
        for prompt, strong in STRONG:
            with self.subTest(prompt=prompt):
                self.assertEqual(signals.read(prompt)["strong"], strong)

    def test_non_text_reads_as_nothing(self):
        self.assertEqual(signals.read(None), {"decision": False, "repeat": False, "strong": False})


if __name__ == "__main__":
    unittest.main()
