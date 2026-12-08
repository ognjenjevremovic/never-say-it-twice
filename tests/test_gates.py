from __future__ import annotations

import json

from tests.redaction_data import SECRET_PROMPT, SECRET_VALUE
from tests.support import ProjectTest

DECISION_NUDGE = (
    "The person's message reads like a decision, preference or correction. If it is one, record it now "
    "with nsit remember (why: their reason, or 'reason not given'; add --until, --paths, --when-command "
    "or --block-* if they said when, where or never)."
)
REPEAT_NUDGE = (
    "They are repeating a correction, so the rule was broken before: record it with --block-command or "
    "--block-paths (or --replaces the rule it repeats) so the action is blocked next time."
)


class GateTest(ProjectTest):
    def session(self, sid: str = "sess-1") -> dict:
        path = self.state_dir / "sessions" / f"{sid}.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def prompt(self, text: str, sid: str = "sess-1"):
        r = self.hook("user-prompt-submit", {"session_id": sid, "prompt": text,
                                             "hook_event_name": "UserPromptSubmit"})
        self.assertEqual(r.code, 0, r)
        return r

    def context(self, r) -> str:
        return r.json()["hookSpecificOutput"]["additionalContext"] if r.out.strip() else ""


class PromptSignalTest(GateTest):
    def test_a_decision_prompt_gets_the_nudge(self):
        r = self.prompt("From now on use pnpm, the lockfile is pnpm's.")
        self.assertIn(DECISION_NUDGE, self.context(r))
        self.assertNotIn(REPEAT_NUDGE, self.context(r))

    def test_a_plain_prompt_gets_nothing(self):
        r = self.prompt("Fix the login bug")
        self.assertEqual(r.out, "")

    def test_a_repeat_prompt_gets_both_lines(self):
        r = self.prompt("I told you again: never edit the lockfile")
        self.assertIn(DECISION_NUDGE, self.context(r))
        self.assertIn(REPEAT_NUDGE, self.context(r))

    def test_code_questions_and_slash_commands_get_nothing(self):
        for text in ("Why does `never` appear here?", "Should we always use pnpm?", "/review always"):
            with self.subTest(text):
                self.assertEqual(self.prompt(text).out, "")

    def test_the_turn_keeps_the_flags_and_a_redacted_excerpt(self):
        self.prompt(f"From now on {SECRET_PROMPT} " + "x" * 300)
        signal = self.session()["signal"]
        self.assertEqual((signal["decision"], signal["repeat"], signal["turn"]), (True, False, 1))
        self.assertTrue(signal["excerpt"].startswith("From now on deploy"))
        self.assertLessEqual(len(signal["excerpt"]), 120)
        self.assertNotIn(SECRET_VALUE, json.dumps(self.session()))

    def test_a_plain_prompt_clears_the_last_turns_flags(self):
        self.prompt("From now on use pnpm")
        self.prompt("Fix the login bug")
        self.assertNotIn("signal", self.session())


class DecisionStopTest(GateTest):
    def stop(self, active: bool = False, sid: str = "sess-1"):
        r = self.hook("stop", {"session_id": sid, "hook_event_name": "Stop", "stop_hook_active": active})
        self.assertEqual(r.code, 0, r)
        return r

    def approved(self, command: str) -> str:
        r = self.hook("pre-tool-use", self.bash_event(command))
        return r.json()["hookSpecificOutput"]["updatedInput"]["command"]

    def ran(self, command: str):
        r = self.hook("post-tool-use", {"tool_name": "Bash", "tool_input": {"command": command},
                                        "tool_response": {"stdout": "Kept r1", "stderr": ""}})
        self.assertEqual(r.code, 0, r)

    def test_stop_after_an_unrecorded_decision_blocks_once_with_the_excerpt(self):
        self.prompt("From now on use pnpm, the lockfile is pnpm's. " + "y" * 200)
        answer = self.stop().json()
        self.assertEqual(answer["decision"], "block")
        excerpt = self.session().get("signal", {}).get("excerpt") or ""
        self.assertIn(
            "This turn's message looked like a decision or correction (\"From now on use pnpm, the lockfile "
            "is pnpm's. yyy", answer["reason"])
        self.assertIn("\") and nothing was recorded. Record it with nsit remember, or say in one line why "
                      "there is nothing to keep.", answer["reason"])
        quoted = answer["reason"].split('("', 1)[1].split('")', 1)[0]
        self.assertLessEqual(len(quoted), 120)
        self.assertEqual(excerpt, "")
        self.assertEqual(self.stop().out, "")

    def test_stop_while_a_stop_hook_is_active_answers_nothing(self):
        self.prompt("From now on use pnpm")
        self.assertEqual(self.stop(active=True).out, "")

    def test_stop_after_a_recording_in_the_turn_answers_nothing(self):
        self.prompt("From now on use pnpm")
        self.ran(self.approved("nsit remember 'Use pnpm' --why 'reason not given'"))
        self.assertEqual(self.stop().out, "")

    def test_a_recording_in_an_earlier_turn_does_not_count(self):
        self.prompt("From now on use pnpm")
        self.ran(self.approved("nsit remember 'Use pnpm' --why 'reason not given'"))
        self.prompt("And we use vitest")
        self.assertEqual(self.stop().json()["decision"], "block")

    def test_stop_after_a_plain_prompt_answers_nothing(self):
        self.prompt("From now on use pnpm")
        self.prompt("Fix the login bug")
        self.assertEqual(self.stop().out, "")
