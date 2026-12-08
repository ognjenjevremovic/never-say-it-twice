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


class RedactionSpeedTest(ProjectTest):
    """100 KB of text that used to make the secret-key pattern rescan itself redacts in under 0.5 s."""

    BLOBS = {
        "a-a-": "a-" * 50_000,
        "dotted": "a." * 50_000,
        "url-safe": "Zm9v-YmFy_" * 10_000,
        "scheme-like": "a+b." * 25_000,
        "url starts": "x://:" * 20_000,
        "key headers": ("-----BEGIN " + "PRIVATE KEY----- ") * 4_000,
    }

    def timed(self, run) -> float:
        import time
        start = time.monotonic()
        result = run()
        self.assertEqual(result.code, 0, result)
        return time.monotonic() - start

    def test_prompt_hook_redacts_a_large_paste_quickly(self):
        small = self.timed(lambda: self.hook("user-prompt-submit", {"prompt": "hi"}))
        for name, blob in self.BLOBS.items():
            with self.subTest(name):
                big = self.timed(lambda: self.hook("user-prompt-submit", {"prompt": blob}))
                self.assertLess(big - small, 0.5)

    def test_remember_redacts_a_large_argument_quickly(self):
        small = self.timed(lambda: self.nsit("remember", "hi", "--why", "x"))
        for name, blob in self.BLOBS.items():
            with self.subTest(name):
                big = self.timed(lambda: self.nsit("remember", blob, "--why", "x"))
                self.assertLess(big - small, 0.5)
