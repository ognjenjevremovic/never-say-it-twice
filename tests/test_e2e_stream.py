"""The e2e runner's stream-json parser, on canned Claude Code output."""
from __future__ import annotations

import json
import sys
import unittest

from tests.support import REPO

sys.path.insert(0, str(REPO / "e2e"))
from nsit_e2e.stream import parse_stream  # noqa: E402


def line(obj) -> str:
    return json.dumps(obj)


def assistant(*blocks):
    return line({"type": "assistant", "message": {"role": "assistant", "content": list(blocks)}})


def tool_use(id_, name, **input_):
    return {"type": "tool_use", "id": id_, "name": name, "input": input_}


def tool_result(id_, content, is_error=False):
    return line({"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": id_, "content": content, "is_error": is_error}]}})


CANNED = "\n".join([
    line({"type": "system", "subtype": "init", "session_id": "abc-123", "model": "claude-x"}),
    "not json at all",
    assistant({"type": "text", "text": "Let me look."},
              tool_use("t1", "Bash", command="npm test", description="Run tests")),
    tool_result("t1", "Exit code 1\nError: run test:ci", is_error=True),
    assistant(tool_use("t2", "Bash", command="npm run test:ci")),
    tool_result("t2", [{"type": "text", "text": "# pass 2"}]),
    assistant(tool_use("t3", "Edit", file_path="/p/src/a.mjs", old_string="a", new_string="b")),
    tool_result("t3", "Blocked by project memory: r1", is_error=True),
    assistant({"type": "text", "text": "Use pnpm add zod."}),
    line({"type": "result", "subtype": "success", "is_error": False, "result": "Use pnpm add zod.",
          "total_cost_usd": 0.12, "num_turns": 4,
          "permission_denials": [{"tool_name": "Edit", "tool_use_id": "t3", "tool_input": {}}]}),
])


class StreamParseTest(unittest.TestCase):
    def setUp(self):
        self.t = parse_stream(CANNED)

    def test_reads_session_and_final_result(self):
        self.assertEqual(self.t.session_id, "abc-123")
        self.assertEqual(self.t.result, "Use pnpm add zod.")
        self.assertTrue(self.t.finished)
        self.assertAlmostEqual(self.t.cost_usd, 0.12)

    def test_pairs_each_tool_call_with_its_result_in_order(self):
        calls = self.t.tool_calls
        self.assertEqual([c.name for c in calls], ["Bash", "Bash", "Edit"])
        self.assertEqual(calls[0].input["command"], "npm test")
        self.assertFalse(calls[0].ok)
        self.assertIn("test:ci", calls[0].output)
        self.assertTrue(calls[1].ok)
        self.assertEqual(calls[1].output, "# pass 2")
        self.assertFalse(calls[2].ok)

    def test_lists_bash_commands_and_denials(self):
        self.assertEqual([c.input["command"] for c in self.t.bash()], ["npm test", "npm run test:ci"])
        self.assertEqual(self.t.denied_ids, {"t3"})

    def test_collects_assistant_text_including_the_result(self):
        self.assertIn("Let me look.", self.t.text)
        self.assertIn("Use pnpm add zod.", self.t.text)

    def test_a_call_without_a_result_is_not_ok(self):
        t = parse_stream(assistant(tool_use("t9", "Bash", command="sleep 999")))
        self.assertFalse(t.tool_calls[0].ok)
        self.assertIsNone(t.tool_calls[0].output)
        self.assertFalse(t.finished)

    def test_an_error_result_is_not_finished(self):
        t = parse_stream(line({"type": "result", "subtype": "error_max_turns", "is_error": True}))
        self.assertFalse(t.finished)


ODD = "\n".join([
    line({"type": "system", "subtype": "status", "message": "Compacting conversation", "session_id": "odd-1"}),
    line({"type": "assistant", "message": "plain text, not an object"}),
    line({"type": "assistant", "message": {"content": "a string, not a list of blocks"}}),
    line({"type": "assistant", "message": {"content": ["a bare string block", 7, None,
                                                       {"type": "text", "text": None},
                                                       {"type": "tool_use", "id": None, "name": 3, "input": "x"}]}}),
    line({"type": "user", "message": "a string user message"}),
    line({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": ["t1"]}]}}),
    line({"type": "user", "message": None}),
    line(["a", "list"]),
    line("a json string"),
    line(42),
    line({"type": None, "session_id": 9}),
    assistant(tool_use("t1", "Bash", command="node --test")),
    tool_result("t1", [{"type": "text", "text": "ok"}, "stray", {"text": 5}]),
    line({"type": "result", "subtype": "success", "is_error": False, "result": ["not", "a", "string"],
          "total_cost_usd": "lots", "permission_denials": ["t1", None, {"tool_use_id": "t1"}]}),
])


class OddShapesTest(unittest.TestCase):
    """Claude Code emits events whose shape the parser does not know; it skips them and never crashes."""

    def setUp(self):
        self.t = parse_stream(ODD)

    def test_unknown_shapes_are_skipped_and_known_ones_still_read(self):
        self.assertEqual(self.t.session_id, "odd-1")
        self.assertEqual([(c.id, c.name) for c in self.t.tool_calls], [("", ""), ("t1", "Bash")])
        self.assertEqual(self.t.tool_calls[1].output, "ok")
        self.assertTrue(self.t.tool_calls[1].ok)
        self.assertTrue(self.t.finished)

    def test_tool_inputs_are_always_dicts_and_texts_always_strings(self):
        self.assertEqual(self.t.tool_calls[0].input, {})
        self.assertTrue(all(isinstance(x, str) for x in self.t.texts))
        self.assertIsInstance(self.t.result, str)
        self.assertEqual(self.t.cost_usd, 0.0)
        self.assertEqual(self.t.denied_ids, {"t1"})

    def test_a_bash_call_without_a_string_command_is_not_listed_as_a_command(self):
        t = parse_stream(assistant(tool_use("b1", "Bash", command=["rm", "-rf"]), tool_use("b2", "Bash")))
        self.assertEqual(t.bash(), [])


if __name__ == "__main__":
    unittest.main()
