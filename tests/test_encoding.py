from __future__ import annotations

import json

from tests.support import ProjectTest

LATIN1 = {"LC_ALL": "en_US.ISO8859-1", "LANG": "en_US.ISO8859-1", "LC_CTYPE": "en_US.ISO8859-1"}
WORD = "Name it “Mitglied” – Grüße"


class Utf8RegardlessOfLocaleTest(ProjectTest):
    def test_remember_succeeds_and_keeps_the_text_exactly(self):
        r = self.nsit("remember", WORD, "--why", "glossary", env=LATIN1)
        self.assertEqual(r.code, 0, r)
        self.assertIn(WORD, r.out)
        self.assertEqual(self.ledger()["rules"][0]["text"], WORD)

    def test_hook_reads_and_writes_utf8(self):
        self.hook("user-prompt-submit", {"prompt": WORD}, env=LATIN1)
        state = json.loads((self.state_dir / "sessions" / "sess-1.json").read_text(encoding="utf-8"))
        self.assertEqual(state["prompt"], WORD)
        self.nsit("remember", WORD, "--why", "x", env=LATIN1)
        r = self.hook("pre-tool-use", self.bash_event(f"nsit remember '{WORD}' --why x"), env=LATIN1)
        self.assertEqual(r.code, 0, r)
        self.assertIn(WORD, r.json()["hookSpecificOutput"]["updatedInput"]["command"])


class Utf8GitUserTest(ProjectTest):
    git_user = "Jürgen Ødegård"

    def test_git_user_name_is_read_as_utf8(self):
        self.nsit("remember", "Use pnpm", "--why", "x", env=LATIN1)
        self.assertEqual(self.ledger()["rules"][0]["by"], "Jürgen Ødegård")
