"""Keeping the instructions clean: duplicates confirm, related rules and lines must say what they replace."""
from __future__ import annotations

from tests.support import ProjectTest


class CleanTest(ProjectTest):
    def remember(self, text: str, *options: str, why: str = "reason not given", env=None):
        return self.nsit("remember", text, "--why", why, *options, env=env)

    def rendered_ids(self) -> list:
        import re
        text = self.rule_file.read_text() if self.rule_file.exists() else ""
        return re.findall(r"\[(r\d+)\]$", text, re.M)


class DuplicateTest(CleanTest):
    def test_the_same_rule_twice_keeps_one_rule_with_a_confirmed_event(self):
        self.assertEqual(self.remember("Use pnpm to install packages", why="lockfile").code, 0)
        r = self.remember("Always use pnpm to install packages.", "--by", "Grace", "--quote", "pnpm, please",
                          env={"NSIT_SESSION_ID": "s2"})
        self.assertEqual(r.code, 0, r)
        self.assertEqual(r.out.strip(), "Already kept as r1; confirmed again.")
        (rule,) = self.ledger()["rules"]
        self.assertEqual(rule["text"], "Use pnpm to install packages")
        confirmed = rule["history"][-1]
        self.assertEqual(confirmed["event"], "confirmed")
        self.assertRegex(confirmed["at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertIn("Grace", confirmed["detail"])
        self.assertIn("pnpm, please", confirmed["detail"])
        self.assertEqual(self.rendered_ids(), ["r1"])


class RelatedRuleTest(CleanTest):
    RELATED = "Refused: the new rule touches what these active rules say:"
    ADVICE = "Run again with --replaces <id> if the new rule changes it, or --force-new if both should stay."

    def setUp(self):
        super().setUp()
        self.assertEqual(self.remember("Use npm", why="the CI image has it").code, 0)
        self.before = (self.ledger_path.read_bytes(), self.rule_file.read_bytes())

    def assert_unchanged(self):
        self.assertEqual((self.ledger_path.read_bytes(), self.rule_file.read_bytes()), self.before)

    def test_a_related_rule_exits_3_names_the_rule_and_stores_nothing(self):
        r = self.remember("Use pnpm, not npm")
        self.assertEqual(r.code, 3, r)
        self.assertIn(self.RELATED, r.out)
        self.assertIn("- Use npm. Why: the CI image has it.", r.out)
        self.assertIn("[r1]", r.out)
        self.assertIn(self.ADVICE, r.out)
        self.assert_unchanged()

    def test_a_duplicate_with_another_scope_is_related(self):
        r = self.remember("Use npm", "--paths", "web/**")
        self.assertEqual(r.code, 3, r)
        self.assert_unchanged()

    def test_replaces_ends_the_old_rule_links_both_and_renders_only_the_new_one(self):
        r = self.remember("Use pnpm, not npm", "--replaces", "r1", why="npm breaks the lockfile")
        self.assertEqual(r.code, 0, r)
        self.assertIn("Kept r2", r.out)
        self.assertIn("r1 is replaced by r2", r.out)
        old, new = self.ledger()["rules"]
        self.assertEqual(old["status"], "replaced")
        self.assertEqual(old["replaced_by"], "r2")
        self.assertEqual(old["history"][-1]["event"], "replaced")
        self.assertEqual(new["replaces"], ["r1"])
        self.assertEqual(new["status"], "active")
        self.assertEqual(self.rendered_ids(), ["r2"])
        self.assertIn("replaces r1", self.rule_file.read_text())

    def test_force_new_keeps_both(self):
        r = self.remember("Use pnpm, not npm", "--force-new")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.rendered_ids(), ["r1", "r2"])
        self.assertEqual([x["status"] for x in self.ledger()["rules"]], ["active", "active"])

    def test_replaces_an_unknown_or_inactive_rule_exits_2_and_stores_nothing(self):
        for rid in ("r9", "x"):
            with self.subTest(rid):
                r = self.remember("Use pnpm, not npm", "--replaces", rid)
                self.assertEqual(r.code, 2, r)
                self.assertIn(rid, r.err)
                self.assert_unchanged()
        self.assertEqual(self.nsit("retire", "r1", "--why", "gone").code, 0)
        before = self.ledger_path.read_bytes()
        r = self.remember("Use pnpm, not npm", "--replaces", "r1")
        self.assertEqual(r.code, 2, r)
        self.assertIn("r1 is ended", r.err)
        self.assertEqual(self.ledger_path.read_bytes(), before)

    def test_an_unrelated_rule_is_kept_without_options(self):
        r = self.remember("Write tests next to the code they cover")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.rendered_ids(), ["r1", "r2"])

    def test_update_does_not_take_the_recording_options(self):
        r = self.nsit("update", "r1", "--force-new")
        self.assertEqual(r.code, 2, r)
