"""Features plug in as modules in `nsit/features/`. These tests drop fixture features into a copy of
the plugin, the way later issues add theirs, and check how the dispatcher merges their answers."""
from __future__ import annotations

import shutil
import tempfile
import textwrap
from pathlib import Path

from tests.support import REPO, ProjectTest

FIXTURES = {
    "zz_boom": """
        def boom(ctx):
            raise RuntimeError("fixture feature failed")

        def register():
            on("PreToolUse", boom, order=5)
            on("SessionStart", boom, order=5)
    """,
    "zz_deny": """
        def deny(ctx):
            command = (ctx.event.get("tool_input") or {}).get("command", "")
            if "--all" in command:
                return {"permission": "deny", "reason": "rule r1 forbids it"}
            if "show" in command:
                return {"context": "r2 applies here"}

        def deny_again(ctx):
            if "--all" in (ctx.event.get("tool_input") or {}).get("command", ""):
                return {"permission": "deny", "reason": "rule r2 forbids it too"}

        def register():
            on("PreToolUse", deny)
            on("PreToolUse", deny_again)
    """,
    "zz_prompt": """
        def first(ctx):
            return {"context": "first note", "system_message": "first message"}

        def second(ctx):
            return {"context": "second note", "system_message": "second message"}

        def stop_once(ctx):
            return {"block": "record the decision"}

        def stop_twice(ctx):
            return {"block": "and the lesson", "context": "ignored for Stop"}

        def register():
            on("UserPromptSubmit", first)
            on("UserPromptSubmit", second)
            on("Stop", stop_once)
            on("Stop", stop_twice)
    """,
}


class FixtureFeaturesTest(ProjectTest):
    @classmethod
    def setUpClass(cls):
        cls.plugin_tmp = Path(tempfile.mkdtemp(prefix="nsit-plugin-")).resolve()
        plugin = cls.plugin_tmp / "solution"
        shutil.copytree(REPO / "solution", plugin, ignore=shutil.ignore_patterns("__pycache__"))
        for name, body in FIXTURES.items():
            (plugin / "lib" / "nsit" / "features" / f"{name}.py").write_text(
                "from nsit.registry import on\n" + textwrap.dedent(body))
        cls.binary = plugin / "bin" / "nsit"

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.plugin_tmp, True)

    def errors(self) -> str:
        path = self.state_dir / "errors.log"
        return path.read_text() if path.exists() else ""

    def test_a_raising_feature_does_not_stop_the_approval(self):
        r = self.hook("pre-tool-use", self.bash_event("nsit list"))
        self.assertEqual(r.code, 0, r)
        self.assertEqual(r.json()["hookSpecificOutput"]["permissionDecision"], "allow")
        self.assertIn("zz_boom", self.errors())
        self.assertIn("fixture feature failed", self.errors())

    def test_a_raising_feature_does_not_stop_the_protocol(self):
        r = self.hook("session-start", {"source": "startup"})
        self.assertIn("nsit remember", r.json()["hookSpecificOutput"]["additionalContext"])
        self.assertIn("hook session-start feature zz_boom", self.errors())

    def test_any_deny_wins_over_the_approval_and_reasons_join(self):
        out = self.hook("pre-tool-use", self.bash_event("nsit list --all")).json()["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertEqual(out["permissionDecisionReason"], "rule r1 forbids it\n\nrule r2 forbids it too")
        self.assertNotIn("updatedInput", out)

    def test_approval_keeps_its_updated_input_next_to_other_context(self):
        out = self.hook("pre-tool-use", self.bash_event("nsit show r1")).json()["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "allow")
        self.assertIn("show r1", out["updatedInput"]["command"])
        self.assertEqual(out["additionalContext"], "r2 applies here")

    def test_context_and_system_messages_join(self):
        out = self.hook("user-prompt-submit", {"prompt": "hi"}).json()
        self.assertEqual(out["hookSpecificOutput"]["additionalContext"], "first note\n\nsecond note")
        self.assertEqual(out["systemMessage"], "first message\nsecond message")

    def test_stop_blocks_at_the_top_level_with_reasons_joined(self):
        out = self.hook("stop", {"stop_hook_active": False}).json()
        self.assertEqual(out, {"decision": "block", "reason": "record the decision\n\nand the lesson"})
