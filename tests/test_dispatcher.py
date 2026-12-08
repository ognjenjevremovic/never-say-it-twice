from __future__ import annotations

from tests.support import ProjectTest

EVENTS = ("session-start", "user-prompt-submit", "pre-tool-use", "post-tool-use",
          "post-tool-use-failure", "stop")


class DispatcherFailSafeTest(ProjectTest):
    def errors(self) -> str:
        path = self.state_dir / "errors.log"
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def test_unreadable_event_answers_nothing_and_logs_the_error(self):
        for event in EVENTS:
            r = self.hook(event, "{not json")
            self.assertEqual((r.code, r.out), (0, ""), event)
        self.assertEqual(len(self.errors().splitlines()), len(EVENTS))
        self.assertIn("pre-tool-use", self.errors())

    def test_state_folder_is_ignored_by_git(self):
        self.hook("stop", "{not json")
        self.assertEqual((self.state_dir / ".gitignore").read_text(), "*\n")

    def test_unknown_event_answers_nothing_and_logs(self):
        r = self.hook("no-such-event", {})
        self.assertEqual((r.code, r.out), (0, ""))
        self.assertIn("no-such-event", self.errors())

    def test_event_without_contributions_answers_nothing(self):
        r = self.hook("post-tool-use-failure", {"tool_name": "Bash", "tool_input": {"command": "ls"}})
        self.assertEqual((r.code, r.out, r.err), (0, "", ""))
        self.assertEqual(self.errors(), "")

    def test_root_comes_from_the_event_cwd_without_claude_project_dir(self):
        r = self.hook("stop", "{not json", env={"CLAUDE_PROJECT_DIR": None})
        self.assertEqual(r.code, 0)
        # Without a readable event there is no cwd, so the error goes to the current folder's project.
        self.assertTrue((self.state_dir / "errors.log").exists())
