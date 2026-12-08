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

    def command_fails(self, command: str, error: str = "Exit code 1\nnpm ERR! missing script: test"):
        r = self.hook("post-tool-use-failure", {"hook_event_name": "PostToolUseFailure", "tool_name": "Bash",
                                                "tool_input": {"command": command}, "error": error})
        self.assertEqual(r.code, 0, r)

    def fail_then_fix(self):
        self.prompt("Run the tests")
        self.command_fails("npm test")
        self.ran("pnpm test")

    PAIR = ("`npm test` failed (npm ERR! missing script: test) and `pnpm test` then worked. If that is how "
            "this project works, record it with nsit learn '<what works>' --why '<what failed>' --failed "
            "'npm test'; if it was a one-off, say so in one line.")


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


class ReadOnlyProjectTest(GateTest):
    def test_the_nudge_is_given_when_the_state_cannot_be_saved(self):
        import os
        import stat
        os.chmod(self.root, stat.S_IRUSR | stat.S_IXUSR | stat.S_IRGRP | stat.S_IXGRP)
        self.addCleanup(os.chmod, self.root, stat.S_IRWXU)
        r = self.prompt("from now on always use pnpm")
        self.assertIn(DECISION_NUDGE, self.context(r))
        self.assertFalse((self.root / ".claude").exists())


class DecisionStopTest(GateTest):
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
        self.prompt("And from now on we use vitest")
        self.assertEqual(self.stop().json()["decision"], "block")

    def test_a_question_naming_a_file_gets_no_nudge_and_no_gate(self):
        self.assertEqual(self.prompt("Do we always need to rebuild after editing setup.py?").out, "")
        self.assertEqual(self.stop().out, "")

    def test_an_exasperated_question_gets_the_repeat_line_but_no_gate(self):
        self.assertIn(REPEAT_NUDGE, self.context(self.prompt("Why are you still using npm?")))
        self.assertEqual(self.stop().out, "")

    def test_only_strong_phrases_and_repeated_corrections_arm_the_gate(self):
        table = [
            # prompt, nudged, gate armed
            ("Fix the login bug; it always fails on Safari.", True, False),
            ("Run the tests until they pass.", False, False),
            ("Refactor total.mjs for now, we can clean up later.", False, False),
            ("Use map instead of a for loop here.", True, False),
            ("Write a test that the API never returns 500 on bad input.", True, False),
            ("Please keep going until the tests are green.", False, False),
            ("We use pnpm here", True, False),
            ("Use vitest instead of jest", True, False),
            ("Never run git push from this repo.", True, True),
            ("We decided to drop Python 3.8", True, True),
            ("I told you: we use pnpm here", True, True),
            ("Run it again", True, False),  # the repeat nudge, but no gate
            ("Keep the feature flag off until the migration is done.", True, False),
            ("Use Vitest instead of Jest in this project.", True, False),
            ("Don't touch billing.py until the audit is finished.", True, False),
            ("We never got the email from the API.", True, False),
        ]
        for n, (text, nudged, armed) in enumerate(table):
            with self.subTest(text):
                r = self.prompt(text, sid=f"s{n}")
                self.assertEqual(DECISION_NUDGE in self.context(r), nudged)
                self.assertEqual(bool(self.stop(sid=f"s{n}").out.strip()), armed)

    def test_stop_after_a_plain_prompt_answers_nothing(self):
        self.prompt("From now on use pnpm")
        self.prompt("Fix the login bug")
        self.assertEqual(self.stop().out, "")


class LessonStopTest(GateTest):
    def test_stop_with_a_pending_lesson_blocks_once_with_the_pair(self):
        self.fail_then_fix()
        answer = self.stop().json()
        self.assertEqual((answer["decision"], answer["reason"]), ("block", self.PAIR))
        self.assertEqual(self.session()["asked_lessons"], [self.session()["pending_lessons"][0]["key"]])
        self.assertEqual(self.stop().out, "")
        self.prompt("Thanks")
        self.assertEqual(self.stop().out, "")

    def test_stop_after_nsit_learn_answers_nothing(self):
        self.fail_then_fix()
        command = self.approved("nsit learn 'Use pnpm test' --why 'npm test has no test script'")
        r = self.nsit("learn", "Use pnpm test", "--why", "npm test has no test script",
                      env={"NSIT_SESSION_ID": "sess-1"})
        self.assertEqual(r.code, 0, r)
        self.ran(command)
        self.assertEqual(self.stop().out, "")

    def test_the_learn_marker_alone_silences_the_lesson_gate(self):
        self.fail_then_fix()
        self.ran(self.approved("nsit learn 'Use pnpm test' --why 'npm test has no test script'"))
        self.assertEqual(self.stop().out, "")

    def test_another_recording_does_not_silence_the_lesson_gate(self):
        self.fail_then_fix()
        self.ran(self.approved("nsit remember 'Use pnpm' --why 'reason not given'"))
        self.assertEqual(self.stop().json()["reason"], self.PAIR)

    def test_a_learn_in_an_earlier_turn_does_not_count(self):
        self.prompt("first")
        self.ran(self.approved("nsit learn 'x' --why 'y'"))
        self.fail_then_fix()
        self.assertEqual(self.stop().json()["reason"], self.PAIR)

    def test_both_reasons_are_joined(self):
        self.prompt("From now on use pnpm")
        self.command_fails("npm test")
        self.ran("pnpm test")
        reason = self.stop().json()["reason"]
        self.assertTrue(reason.startswith("This turn's message looked like a decision"), reason)
        self.assertTrue(reason.endswith("\n\n" + self.PAIR), reason)

    def test_the_lesson_asked_about_can_still_be_learned_from_its_failure(self):
        self.fail_then_fix()
        self.stop()
        r = self.nsit("learn", "Use pnpm test", "--why", "no test script", "--failed", "npm test",
                      env={"NSIT_SESSION_ID": "sess-1"})
        self.assertEqual(r.code, 0, r)
        (rule,) = self.ledger()["rules"]
        self.assertEqual((rule["source"]["type"], rule["source"]["command"]), ("failure", "npm test"))


class LongCommandLessonTest(GateTest):
    LONG_FAILED = "npm test -- --reporter=verbose " + " ".join(f"src/module_{i:02}.test.js" for i in range(20))
    LONG_FIXED = "pnpm test -- --reporter=verbose " + " ".join(f"src/module_{i:02}.test.js" for i in range(20))

    def long_fail_then_fix(self):
        self.assertGreater(len(self.LONG_FAILED), 200)
        self.prompt("Run the tests")
        self.command_fails(self.LONG_FAILED)
        self.ran(self.LONG_FIXED)

    def test_a_command_too_long_to_name_is_not_offered_as_failed(self):
        self.long_fail_then_fix()
        reason = self.stop().json()["reason"]
        self.assertIn("failed (npm ERR! missing script: test) and `pnpm test", reason)
        self.assertIn("record it with nsit learn '<what works>' --why '<what failed>'; if it was a one-off",
                      reason)
        self.assertNotIn("--failed", reason)

    def test_the_lesson_still_attaches_to_its_failure_without_failed(self):
        self.long_fail_then_fix()
        self.stop()
        r = self.nsit("learn", "Use pnpm test with the reporter flag", "--why", "npm test has no test script",
                      env={"NSIT_SESSION_ID": "sess-1"})
        self.assertEqual(r.code, 0, r)
        (rule,) = self.ledger()["rules"]
        self.assertEqual(rule["source"]["type"], "failure", rule["source"])
        self.assertTrue(rule["source"]["command"].startswith("npm test -- --reporter=verbose"))

    def test_every_offered_failed_command_is_accepted_by_learn(self):
        failed = "npm test -- --grep 'it works'"
        self.prompt("Run the tests")
        self.command_fails(failed)
        self.ran("pnpm test -- --grep 'it works'")
        self.assertIn("--failed 'npm test -- --grep '\"'\"'it works'\"'\"''", self.stop().json()["reason"])
        r = self.nsit("learn", "Use pnpm test", "--why", "no test script", "--failed", failed,
                      env={"NSIT_SESSION_ID": "sess-1"})
        self.assertEqual(r.code, 0, r)
