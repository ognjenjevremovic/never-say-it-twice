from __future__ import annotations

import json
import os
import time

from tests.support import ProjectTest


# ISSUE-09 consolidates the protocol back under 1500 characters; until then the scope and end-condition
# paragraphs, each written to fit alone, sit side by side.
PROTOCOL_LIMIT = 1700


class SessionStartTest(ProjectTest):
    def start(self):
        r = self.hook("session-start", {"hook_event_name": "SessionStart", "source": "startup"})
        self.assertEqual(r.code, 0, r)
        return r

    def protocol(self) -> str:
        out = self.start().json()["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "SessionStart")
        return out["additionalContext"]

    def test_protocol_is_short_and_names_everything_needed(self):
        text = self.protocol()
        self.assertLessEqual(len(text), PROTOCOL_LIMIT)
        for needle in (".claude/rules/never-say-it-twice.md", "decision", "preference",
                       "convention", "name", "correction", "in passing",
                       "nsit remember '", "--why '", "reason not given",
                       "nsit learn", "nsit retire", "nsit help"):
            self.assertIn(needle, text)

    def test_protocol_says_nsit_runs_as_its_own_command(self):
        text = self.protocol()
        self.assertLessEqual(len(text), PROTOCOL_LIMIT)
        for needle in ("its own command", "`;`", "`&&`", "pipe", "permission prompt"):
            self.assertIn(needle, text)

    def test_protocol_states_facts_rather_than_orders(self):
        text = self.protocol().lower()
        for order in ("you must", "always ", "never ", "do not", "don't", "make sure"):
            self.assertNotIn(order, text)

    def test_renders_rule_file_only_when_there_are_rules(self):
        self.start()
        self.assertFalse(self.rule_file.exists())
        self.nsit("remember", "Use pnpm", "--why", "lockfile")
        self.rule_file.unlink()
        self.start()
        self.assertIn("[r1]", self.rule_file.read_text())
        data = self.ledger()
        data["rules"][0]["status"] = "ended"
        self.ledger_path.write_text(json.dumps(data))
        self.start()
        self.assertFalse(self.rule_file.exists())

    def test_rule_file_is_written_only_when_content_changed(self):
        self.nsit("remember", "Use pnpm", "--why", "lockfile")
        old = time.time() - 3600
        os.utime(self.rule_file, (old, old))
        self.start()
        self.assertEqual(int(self.rule_file.stat().st_mtime), int(old))

    def test_removes_session_files_older_than_seven_days(self):
        sessions = self.state_dir / "sessions"
        sessions.mkdir(parents=True)
        stale, fresh = sessions / "old.json", sessions / "new.json"
        for f in (stale, fresh):
            f.write_text("{}")
        eight_days = time.time() - 8 * 86400
        os.utime(stale, (eight_days, eight_days))
        self.start()
        self.assertFalse(stale.exists())
        self.assertTrue(fresh.exists())

    def test_creates_the_ignored_state_folder(self):
        self.start()
        self.assertEqual((self.state_dir / ".gitignore").read_text(), "*\n")

    def test_corrupt_ledger_is_logged_and_the_protocol_still_arrives(self):
        self.ledger_path.parent.mkdir(parents=True)
        self.ledger_path.write_text("{broken")
        r = self.hook("session-start", {"source": "startup"})
        self.assertEqual(r.code, 0)
        self.assertIn("nsit remember", r.json()["hookSpecificOutput"]["additionalContext"])
        self.assertIn("hook session-start feature protocol", (self.state_dir / "errors.log").read_text())
