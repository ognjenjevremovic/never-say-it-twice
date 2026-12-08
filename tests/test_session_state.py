from __future__ import annotations

import json

from tests.redaction_data import SECRET_PROMPT, SECRET_VALUE
from tests.support import ProjectTest


class SessionStateTest(ProjectTest):
    def session(self, sid: str = "sess-1") -> dict:
        return json.loads((self.state_dir / "sessions" / f"{sid}.json").read_text())

    def prompt(self, text: str, sid: str = "sess-1"):
        return self.hook("user-prompt-submit", {"session_id": sid, "prompt": text,
                                                "hook_event_name": "UserPromptSubmit"})

    def test_prompt_records_turn_and_excerpt(self):
        r = self.prompt("From now on use pnpm. " + "x" * 400)
        self.assertEqual((r.code, r.out), (0, ""))
        state = self.session()
        self.assertEqual(state["turn"], 1)
        self.assertEqual(len(state["prompt"]), 280)
        self.assertTrue(state["prompt"].startswith("From now on use pnpm."))
        self.prompt("second")
        self.assertEqual((self.session()["turn"], self.session()["prompt"]), (2, "second"))

    def test_prompt_excerpt_is_redacted(self):
        self.prompt(SECRET_PROMPT)
        raw = (self.state_dir / "sessions" / "sess-1.json").read_text()
        self.assertNotIn(SECRET_VALUE, raw)
        self.assertIn("[redacted]", raw)

    def test_approval_records_a_recording_this_turn(self):
        self.prompt("use pnpm")
        self.prompt("really, use pnpm")
        self.hook("pre-tool-use", self.bash_event("nsit remember 'Use pnpm' --why 'lockfile'"))
        self.assertEqual(self.session()["recorded_turn"], 2)

    def test_refused_command_records_nothing(self):
        self.prompt("hi")
        self.hook("pre-tool-use", self.bash_event("nsit list | sh"))
        self.assertIsNone(self.session().get("recorded_turn"))

    def test_remember_quotes_the_last_prompt_when_no_quote_is_given(self):
        self.prompt("we use pnpm here, npm breaks the lockfile")
        self.nsit("remember", "Use pnpm", "--why", "lockfile", env={"NSIT_SESSION_ID": "sess-1"})
        quote = self.ledger()["rules"][0]["source"]["quote"]
        self.assertEqual(quote, "we use pnpm here, npm breaks the lockfile")

    def test_session_id_cannot_escape_the_sessions_folder(self):
        self.prompt("hello", sid="../../evil")
        files = [p.name for p in (self.state_dir / "sessions").iterdir()]
        self.assertEqual(len(files), 1)
        self.assertFalse((self.root / ".claude" / "evil.json").exists())
