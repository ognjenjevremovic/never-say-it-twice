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
