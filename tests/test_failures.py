from __future__ import annotations

import json
import re

from tests.support import NSIT, CHECK_SECRET_RE, ProjectTest

# Built at runtime so this file never matches ./check's secret scan.
TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
PASSWORD_VALUE = "hunter2xyz"


class FailureTest(ProjectTest):
    def session(self, sid: str = "sess-1") -> dict:
        path = self.state_dir / "sessions" / f"{sid}.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def fail(self, command: str, error: str = "Exit code 1\nnpm ERR! missing script: test",
             session: str = "sess-1", **extra):
        payload = {"session_id": session, "hook_event_name": "PostToolUseFailure",
                   "tool_name": "Bash", "tool_input": {"command": command}, "error": error}
        payload.update(extra)
        r = self.hook("post-tool-use-failure", payload)
        self.assertEqual(r.code, 0, r)
        return r

    def work(self, command: str, session: str = "sess-1"):
        payload = {"session_id": session, "hook_event_name": "PostToolUse", "tool_name": "Bash",
                   "tool_input": {"command": command},
                   "tool_response": {"stdout": "ok", "stderr": "", "interrupted": False}}
        r = self.hook("post-tool-use", payload)
        self.assertEqual(r.code, 0, r)
        return r

    def failures(self) -> list:
        return self.ledger()["failures"] if self.ledger_path.exists() else []

    def errors_log(self) -> str:
        path = self.state_dir / "errors.log"
        return path.read_text() if path.exists() else ""


class RecordFailureTest(FailureTest):
    def test_keeps_command_and_signature_for_the_session_and_answers_nothing(self):
        r = self.fail("npm test", "Exit code 1\n\n  npm ERR! missing script: test  \nmore")
        self.assertEqual(r.out, "")
        (pending,) = self.session()["pending_failures"]
        self.assertEqual(pending["command"], "npm test")
        self.assertEqual(pending["signature"], "npm ERR! missing script: test")
        self.assertRegex(pending["at"], r"^\d{4}-\d\d-\d\dT")
        self.assertEqual(self.errors_log(), "")

    def test_signature_is_the_first_line_without_an_exit_code_line(self):
        self.fail("make", "make: *** No targets specified.\nStop.")
        self.assertEqual(self.session()["pending_failures"][0]["signature"],
                         "make: *** No targets specified.")

    def test_signature_and_command_are_capped(self):
        self.fail("pytest " + "a" * 300, "Exit code 2\n" + "E" * 400)
        pending = self.session()["pending_failures"][0]
        self.assertLessEqual(len(pending["command"]), 200)
        self.assertLessEqual(len(pending["signature"]), 160)
        self.assertTrue(pending["signature"].startswith("EEEE"))

    def test_counts_in_the_ledger_by_command_and_signature(self):
        self.fail("npm  test", session="s1")
        self.fail("npm test", session="s1")
        self.fail("npm test", session="s2")
        self.fail("npm test", "Exit code 1\nother error", session="s2")
        first, second = self.failures()
        self.assertEqual(first["command"], "npm test")
        self.assertEqual(first["signature"], "npm ERR! missing script: test")
        self.assertEqual(first["count"], 3)
        self.assertEqual(first["sessions"], ["s1", "s2"])
        self.assertRegex(first["last"], r"^\d{4}-\d\d-\d\dT")
        self.assertEqual((second["signature"], second["count"], second["sessions"]),
                         ("other error", 1, ["s2"]))

    def test_session_and_ledger_lists_are_capped(self):
        for i in range(12):
            self.fail(f"tool{i} run", session=f"s{i}")
        pending = self.session("s11")["pending_failures"]
        self.assertEqual(len(pending), 1)
        for i in range(12):
            self.fail(f"tool{i} run")
        self.assertEqual([p["command"] for p in self.session()["pending_failures"]],
                         [f"tool{i} run" for i in range(2, 12)])
        for i in range(12):
            self.fail("same cmd", session=f"x{i}")
        same = [f for f in self.failures() if f["command"] == "same cmd"][0]
        self.assertEqual(same["sessions"], [f"x{i}" for i in range(2, 12)])
        for i in range(60):
            self.fail(f"other{i}", session="s1")
        failures = self.failures()
        self.assertEqual(len(failures), 50)
        self.assertEqual(failures[-1]["command"], "other59")
        self.assertNotIn("tool0 run", [f["command"] for f in failures])

    def test_skips_interrupts_other_tools_and_the_plugins_own_commands(self):
        self.fail("npm test", is_interrupt=True)
        self.fail("npm test", tool_name="Edit")
        self.fail("nsit learn 'x' --why 'y'")
        self.fail(f"NSIT_SESSION_ID='sess-1' NSIT_PROJECT_DIR='{self.root}' '{NSIT}' learn 'x' --why 'y'")
        self.assertEqual(self.session().get("pending_failures", []), [])
        self.assertEqual(self.failures(), [])

    def test_no_secret_from_the_command_or_error_is_kept(self):
        command = f"curl -H 'Authorization: token {TOKEN}' https://api.example.com --password={PASSWORD_VALUE}"
        error = f"Exit code 22\ncurl: (22) 401 for postgres://admin:{PASSWORD_VALUE}@db:5432 using {TOKEN}"
        self.fail(command, error)
        self.assertTrue(self.session()["pending_failures"])
        self.assertTrue(self.failures())
        for path in self.written_files():
            text = path.read_text(encoding="utf-8", errors="replace")
            self.assertNotIn(TOKEN, text, path)
            self.assertNotIn(PASSWORD_VALUE, text, path)
            self.assertIsNone(re.search(CHECK_SECRET_RE, text), path)
