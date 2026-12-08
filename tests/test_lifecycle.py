from __future__ import annotations

import json

from tests.support import ProjectTest


class RetireTest(ProjectTest):
    def setUp(self):
        super().setUp()
        self.nsit("remember", "Leave checkout alone", "--why", "redesign in flight")
        self.nsit("remember", "Use pnpm", "--why", "lockfile")

    def test_retire_ends_the_rule_keeps_history_and_rerenders(self):
        r = self.nsit("retire", "r1", "--why", "the redesign shipped")
        self.assertEqual(r.code, 0, r)
        self.assertIn("r1", r.out)
        rule = self.ledger()["rules"][0]
        self.assertEqual(rule["status"], "ended")
        self.assertEqual(rule["ended"]["reason"], "retired: the redesign shipped")
        self.assertEqual(rule["history"][-1]["event"], "retired")
        self.assertEqual(rule["history"][-1]["detail"], "the redesign shipped")
        rendered = self.rule_file.read_text()
        self.assertNotIn("Leave checkout alone", rendered)
        self.assertIn("Use pnpm", rendered)

    def test_retire_unknown_or_already_ended_id_exits_2(self):
        r = self.nsit("retire", "r9", "--why", "x")
        self.assertEqual(r.code, 2)
        self.assertIn("r9", r.err)
        self.nsit("retire", "r1", "--why", "done")
        before = self.ledger()
        r = self.nsit("retire", "r1", "--why", "again")
        self.assertEqual(r.code, 2)
        self.assertIn("already ended", r.err)
        self.assertEqual(self.ledger(), before)

    def test_retire_needs_a_reason(self):
        self.assertEqual(self.nsit("retire", "r1").code, 2)
        self.assertEqual(self.nsit("retire", "r1", "--why", "  ").code, 2)
        self.assertEqual(self.ledger()["rules"][0]["status"], "active")

    def test_retire_reason_is_redacted(self):
        secret = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
        self.nsit("retire", "r1", "--why", "token " + secret + " rotated")
        self.assertNotIn(secret, self.ledger_path.read_text())


class UpdateTest(ProjectTest):
    def setUp(self):
        super().setUp()
        self.nsit("remember", "Use npm", "--why", "habit")

    def test_update_changes_fields_keeps_old_values_and_rerenders(self):
        r = self.nsit("update", "r1", "--text", "Use pnpm", "--why", "npm breaks the lockfile",
                      "--by", "Grace")
        self.assertEqual(r.code, 0, r)
        self.assertIn("r1", r.out)
        rule = self.ledger()["rules"][0]
        self.assertEqual((rule["text"], rule["why"], rule["by"]), ("Use pnpm", "npm breaks the lockfile", "Grace"))
        event = rule["history"][-1]
        self.assertEqual(event["event"], "updated")
        for old in ('text was "Use npm"', 'why was "habit"', 'by was "Ada Lovelace"'):
            self.assertIn(old, event["detail"])
        rendered = self.rule_file.read_text()
        self.assertIn("- Use pnpm. Why: npm breaks the lockfile. (Grace,", rendered)
        self.assertNotIn("Use npm", rendered)

    def test_update_until_sets_a_condition_that_then_ends_the_rule(self):
        r = self.nsit("update", "r1", "--until", "date:2020-01-01")
        self.assertEqual(r.code, 0, r)
        rule = self.ledger()["rules"][0]
        self.assertEqual(rule["until"]["text"], "until 2020-01-01")
        self.assertIn("until was null", rule["history"][-1]["detail"])
        self.assertIn("Ends: until 2020-01-01.", self.rule_file.read_text())
        r = self.hook("user-prompt-submit", {"prompt": "go"})
        self.assertIn("Rule r1 ended", r.out)

    def test_update_unknown_id_or_nothing_to_change_exits_2(self):
        before = self.ledger()
        r = self.nsit("update", "r9", "--text", "x")
        self.assertEqual(r.code, 2)
        self.assertIn("r9", r.err)
        r = self.nsit("update", "r1")
        self.assertEqual(r.code, 2)
        self.assertIn("nothing to change", r.err)
        self.assertEqual(self.ledger(), before)

    def test_update_with_the_same_values_changes_nothing(self):
        before = self.ledger()
        r = self.nsit("update", "r1", "--why", "habit")
        self.assertEqual(r.code, 0, r)
        self.assertIn("unchanged", r.out)
        self.assertEqual(self.ledger(), before)

    def test_update_text_is_redacted(self):
        secret = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
        r = self.nsit("update", "r1", "--why", "token " + secret)
        self.assertEqual(r.code, 0, r)
        self.assertNotIn(secret, self.ledger_path.read_text())
        self.assertIn("[redacted]", r.out)

    def test_show_lists_updates_in_history(self):
        self.nsit("update", "r1", "--text", "Use pnpm")
        shown = json.loads(self.nsit("show", "r1").out)
        self.assertEqual([h["event"] for h in shown["history"]], ["created", "updated"])
