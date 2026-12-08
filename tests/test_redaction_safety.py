"""Redaction must never damage what it writes, and must stay fast on any input."""
from __future__ import annotations

import json

from tests.support import ProjectTest


class RedactionKeepsFilesValidTest(ProjectTest):
    def prompt(self, text: str):
        return self.hook("user-prompt-submit", {"session_id": "sess-1", "prompt": text})

    def session(self) -> dict:
        return json.loads((self.state_dir / "sessions" / "sess-1.json").read_text())

    def test_secret_named_keys_without_a_value_leave_valid_json(self):
        r = self.nsit("remember", "Use the gateway", "--why", "the API needs auth:",
                      "--quote", "my password:", env={"NSIT_SESSION_ID": "sess-1"})
        self.assertEqual(r.code, 0, r)
        rule = self.ledger()["rules"][0]
        self.assertEqual(rule["why"], "the API needs auth:")
        self.assertEqual(rule["source"]["quote"], "my password:")
        self.assertEqual(self.nsit("list").code, 0)

        self.prompt("which value goes after token=")
        self.prompt("and after secret:")
        state = self.session()
        self.assertEqual(state["turn"], 2)
        self.assertEqual(state["prompt"], "and after secret:")

    def test_a_cut_excerpt_ending_in_a_key_leaves_valid_json(self):
        self.prompt("x" * 274 + " pwd: hunter2")
        self.assertEqual(self.session()["turn"], 1)
        self.assertNotIn("hunter2", (self.state_dir / "sessions" / "sess-1.json").read_text())
