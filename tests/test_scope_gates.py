from __future__ import annotations

import json

from tests.support import ProjectTest

LAST = "If the command already follows it, run it again unchanged."


def decision(result):
    if not result.out.strip():
        return None, None
    out = result.json()["hookSpecificOutput"]
    return out.get("permissionDecision"), out.get("permissionDecisionReason")


class CommandGateTest(ProjectTest):
    def setUp(self):
        super().setUp()
        r = self.nsit("remember", "Run migrations with --dry-run first", "--why", "prod broke once",
                      "--when-command", r"\bmigrate\b")
        self.assertEqual(r.code, 0, r)

    def bash(self, command, session="sess-1"):
        return self.hook("pre-tool-use", self.bash_event(command, session=session))

    def test_first_matching_command_in_a_session_is_denied_once_with_the_rule(self):
        r = self.bash("python manage.py migrate")
        self.assertEqual(r.code, 0, r)
        verdict, reason = decision(r)
        self.assertEqual(verdict, "deny")
        lines = reason.splitlines()
        self.assertEqual(lines[0], "Project memory for this command (shown once per session):")
        self.assertTrue(lines[1].startswith("- Run migrations with --dry-run first. Why: prod broke once."))
        self.assertTrue(lines[1].endswith("[r1]"))
        self.assertEqual(lines[-1], LAST)

        self.assertEqual(decision(self.bash("python manage.py migrate")), (None, None))
        self.assertEqual(decision(self.bash("python manage.py migrate", session="sess-2"))[0], "deny")

    def test_non_matching_and_nsit_commands_pass(self):
        self.assertEqual(decision(self.bash("python manage.py migrations-check")), (None, None))
        verdict, _ = decision(self.bash("nsit list"))
        self.assertEqual(verdict, "allow")
        self.assertEqual(decision(self.bash("nsit retire r1 --why 'migrate is gone'"))[0], "allow")
        self.assertEqual(decision(self.bash("python manage.py migrate"))[0], "deny")

    def test_ended_rules_are_not_surfaced(self):
        data = self.ledger()
        data["rules"][0]["status"] = "ended"
        self.ledger_path.write_text(json.dumps(data))
        self.assertEqual(decision(self.bash("python manage.py migrate")), (None, None))

    def test_surfaced_ids_live_in_the_session_state(self):
        self.bash("python manage.py migrate")
        state = json.loads((self.state_dir / "sessions" / "sess-1.json").read_text())
        self.assertEqual(state["surfaced"], ["r1"])

    def test_several_matching_rules_come_in_one_deny(self):
        self.nsit("remember", "Back up the database first", "--why", "no undo", "--when-command", "migrate")
        _, reason = decision(self.bash("./manage.py migrate"))
        self.assertIn("[r1]", reason)
        self.assertIn("[r2]", reason)
