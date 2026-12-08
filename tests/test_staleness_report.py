from __future__ import annotations

from tests.support import ProjectTest


def context(result) -> str:
    if not result.out.strip():
        return ""
    return result.json().get("hookSpecificOutput", {}).get("additionalContext", "")


class StalenessReportTest(ProjectTest):
    def setUp(self):
        super().setUp()
        (self.root / "src").mkdir()
        (self.root / "src" / "app.py").write_text("")
        (self.root / "CLAUDE.md").write_text("Entry: `src/app.py`.\nOld: `src/old.py`.\n")

    def post(self, tool: str, session: str = "sess-1", **tool_input):
        return self.hook("post-tool-use", {"session_id": session, "hook_event_name": "PostToolUse",
                                           "tool_name": tool, "tool_input": tool_input,
                                           "tool_response": {}})

    def test_session_start_reports_each_finding_once_per_session(self):
        r = self.hook("session-start", {"source": "startup"})
        self.assertIn("Instructions that look stale:\n- CLAUDE.md:2: `src/old.py` does not exist. "
                      "Fix the path or remove it.", context(r))
        again = self.hook("session-start", {"source": "resume"})
        self.assertNotIn("look stale", context(again))
        self.assertNotIn("look stale", context(self.post("Bash", command="git mv a b")))
        new_session = self.hook("session-start", {"source": "startup", "session_id": "sess-2"})
        self.assertIn("`src/old.py` does not exist", context(new_session))

    def test_a_move_reports_only_the_new_finding(self):
        self.hook("session-start", {"source": "startup"})
        (self.root / "src" / "app.py").rename(self.root / "src" / "main.py")
        r = self.post("Bash", command="git mv src/app.py src/main.py")
        text = context(r)
        self.assertIn("- CLAUDE.md:1: `src/app.py` does not exist.", text)
        self.assertNotIn("src/old.py", text)
        self.assertEqual(context(self.post("Bash", command="rm -f x")), "")

    def test_only_changes_that_can_move_code_trigger_a_rescan(self):
        quiet = [
            ("Bash", {"command": "ls src"}),
            ("Bash", {"command": "terraform apply"}),
            ("Edit", {"file_path": str(self.root / "src" / "app.py")}),
            ("Read", {"file_path": str(self.root / "CLAUDE.md")}),
        ]
        for tool, tool_input in quiet:
            with self.subTest(tool_input):
                self.assertEqual(context(self.post(tool, session="s-" + tool + str(len(str(tool_input))),
                                                   **tool_input)), "")
        loud = [
            ("Bash", {"command": "mv src/a src/b"}),
            ("Bash", {"command": "cd src && git rm old.py"}),
            ("Bash", {"command": "rm -rf build"}),
            ("Write", {"file_path": str(self.root / "package.json")}),
            ("Edit", {"file_path": "Makefile"}),
            ("Edit", {"file_path": str(self.root / "pnpm-lock.yaml")}),
            ("MultiEdit", {"file_path": str(self.root / "docs" / "CLAUDE.md")}),
            ("Write", {"file_path": str(self.root / ".claude" / "rules" / "api.md")}),
            ("Edit", {"file_path": str(self.root / "AGENTS.md")}),
        ]
        for i, (tool, tool_input) in enumerate(loud):
            with self.subTest(tool_input):
                self.assertIn("`src/old.py` does not exist", context(self.post(tool, session=f"loud-{i}",
                                                                               **tool_input)))

    def test_at_most_eight_findings_then_the_rest_later(self):
        (self.root / "CLAUDE.md").write_text("".join(f"`src/gone{i:02}.py`\n" for i in range(11)))
        text = context(self.hook("session-start", {"source": "startup"}))
        lines = [l for l in text.splitlines() if l.startswith("- CLAUDE.md:")]
        self.assertEqual(len(lines), 8)
        self.assertIn("(3 more: run nsit check)", text)
        later = context(self.post("Edit", file_path="CLAUDE.md"))
        self.assertEqual(len([l for l in later.splitlines() if l.startswith("- CLAUDE.md:")]), 3)
        self.assertNotIn("more: run nsit check", later)

    def test_no_findings_no_report(self):
        (self.root / "CLAUDE.md").write_text("Entry: `src/app.py`.\n")
        self.assertNotIn("look stale", context(self.hook("session-start", {"source": "startup"})))
