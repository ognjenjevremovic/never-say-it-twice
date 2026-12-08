from __future__ import annotations

import json
import subprocess

from tests.support import ProjectTest, base_env


class GitProjectTest(ProjectTest):
    """A project with git helpers and one first commit."""

    def setUp(self):
        super().setUp()
        self.git("config", "user.email", "ada@example.invalid")
        self.git("checkout", "-q", "-b", "main")
        self.commit("first")

    def git(self, *args: str) -> str:
        out = subprocess.run(["git", "-C", str(self.root), *args], check=True,
                             capture_output=True, text=True, env=base_env())
        return out.stdout.strip()

    def commit(self, message: str) -> str:
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "--short", "HEAD")


class UntilOptionTest(GitProjectTest):
    def test_until_is_stored_with_kind_value_text_and_rendered(self):
        r = self.nsit("remember", "Leave checkout alone", "--why", "redesign in flight",
                      "--until", "merged:redesign")
        self.assertEqual(r.code, 0, r)
        until = self.ledger()["rules"][0]["until"]
        self.assertEqual(until["kind"], "merged")
        self.assertEqual(until["value"], "redesign")
        self.assertEqual(until["text"], "until branch `redesign` is merged")
        self.assertEqual(until["baseline"], self.git("rev-parse", "--short=12", "HEAD"))
        self.assertIn("Ends: until branch `redesign` is merged.", self.rule_file.read_text())

    def test_texts_for_every_form(self):
        cases = {
            "tag:v2.*": "until a new tag matching `v2.*` is created",
            "version:>=2.0.0": "until the project version is >= 2.0.0",
            "date:2030-01-31": "until 2030-01-31",
            "exists:src/new": "until `src/new` exists",
            "gone:src/old": "until `src/old` is gone",
            "commit:drop legacy": 'until a commit mentions "drop legacy"',
            "the person says so": "until the person says so",
            "until the demo is over": "until the demo is over",
        }
        for condition, text in cases.items():
            with self.subTest(condition):
                r = self.nsit("remember", "Rule " + condition, "--why", "x", "--until", condition)
                self.assertEqual(r.code, 0, r)
                self.assertEqual(self.ledger()["rules"][-1]["until"]["text"], text)
        kinds = [rule["until"]["kind"] for rule in self.ledger()["rules"]]
        self.assertEqual(kinds, ["tag", "version", "date", "exists", "gone", "commit", "manual", "manual"])

    def test_tag_records_matching_tags_at_creation(self):
        self.git("tag", "v1.0.0")
        self.git("tag", "other")
        self.nsit("remember", "Freeze the API", "--why", "release", "--until", "tag:v*")
        self.assertEqual(self.ledger()["rules"][0]["until"]["tags"], ["v1.0.0"])

    def test_a_condition_redaction_would_change_is_refused(self):
        secret = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
        r = self.nsit("remember", "Rule", "--why", "x", "--until", "exists:" + secret)
        self.assertEqual(r.code, 2, r)
        self.assertIn("secret", r.err)
        self.assertFalse(self.ledger_path.exists())

    def test_outside_git_the_baseline_is_empty(self):
        outside = self.tmp / "plain"
        outside.mkdir()
        r = self.nsit("remember", "Rule", "--why", "x", "--until", "merged:redesign",
                      env={"NSIT_PROJECT_DIR": str(outside)})
        self.assertEqual(r.code, 0, r)
        ledger = json.loads((outside / ".claude/never-say-it-twice/memory.json").read_text())
        self.assertIsNone(ledger["rules"][0]["until"]["baseline"])
