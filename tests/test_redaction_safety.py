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


class RedactionBoundsDoNotLeakTest(ProjectTest):
    def test_long_secret_key_names(self):
        key = "SOME_SERVICE_PRODUCTION_PRIMARY_DATABASE_ADMIN_PASS" + "WORD"
        self.nsit("remember", f"Staging uses {key}: hunterxyz", "--why", "x")
        self.assertNotIn("hunterxyz", self.ledger()["rules"][0]["text"])

    def test_private_key_without_end_marker_is_redacted_to_the_end(self):
        body = "QUJD/REVG/" * 700
        self.nsit("remember", "Key: -----BEGIN " + "PRIVATE KEY----- " + body, "--why", "x")
        text = self.ledger()["rules"][0]["text"]
        self.assertNotIn("QUJD", text)
        self.assertTrue(text.startswith("Key: [redacted]"))

    def test_token_cut_at_the_prompt_window_never_reaches_the_excerpt(self):
        token = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
        self.hook("user-prompt-submit", {"prompt": " " * 1990 + "x " + token})
        raw = (self.state_dir / "sessions" / "sess-1.json").read_text()
        self.assertNotIn("A1b2C3", raw)
        self.assertNotIn("gh" + "p_", raw)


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
