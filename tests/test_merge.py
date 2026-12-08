"""Table tests for the dispatcher's merge, the contract every feature's handler relies on."""
from __future__ import annotations

import sys
import unittest

from tests.support import REPO

sys.path.insert(0, str(REPO / "solution" / "lib"))
from nsit.dispatch import merge  # noqa: E402


class MergeTest(unittest.TestCase):
    def test_nothing_from_nobody(self):
        self.assertIsNone(merge("SessionStart", [None, {}, None]))

    def test_context_joined_with_blank_lines(self):
        out = merge("UserPromptSubmit", [{"context": "a"}, None, {"context": "b"}])
        self.assertEqual(out, {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                      "additionalContext": "a\n\nb"}})

    def test_deny_wins_and_reasons_join(self):
        out = merge("PreToolUse", [
            {"permission": "allow", "reason": "own", "updated_input": {"command": "x"}},
            {"permission": "deny", "reason": "rule r1"},
            {"permission": "deny", "reason": "rule r2"},
        ])["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertEqual(out["permissionDecisionReason"], "rule r1\n\nrule r2")
        self.assertNotIn("updatedInput", out)

    def test_allow_carries_updated_input(self):
        out = merge("PreToolUse", [{"permission": "allow", "updated_input": {"command": "x"}},
                                   {"context": "note"}])["hookSpecificOutput"]
        self.assertEqual((out["permissionDecision"], out["updatedInput"], out["additionalContext"]),
                         ("allow", {"command": "x"}, "note"))

    def test_stop_block_is_top_level(self):
        out = merge("Stop", [{"block": "record it"}, {"block": "and the lesson"}])
        self.assertEqual(out, {"decision": "block", "reason": "record it\n\nand the lesson"})

    def test_system_messages_join(self):
        out = merge("SessionStart", [{"system_message": "a"}, {"system_message": "b"}])
        self.assertEqual(out, {"systemMessage": "a\nb"})


if __name__ == "__main__":
    unittest.main()
