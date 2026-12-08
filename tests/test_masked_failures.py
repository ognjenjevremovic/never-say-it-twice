"""ISSUE-10: a Bash call that exits 0 only because a pipe or `|| true` hid the failure is still a failure."""
from __future__ import annotations

from tests.support import NSIT, ProjectTest
from tests.test_failures import TOKEN, FailureTest

TAP_FAIL = "TAP version 13\nok 1 - adds\nnot ok 2 - subtracts\n1..2\n# tests 2\n# pass 1\n# fail 1\n"
TAP_PASS = "TAP version 13\nok 1 - adds\nok 2 - subtracts\n1..2\n# tests 2\n# pass 2\n# fail 0\n"

# (command, stdout, the signature a failure keeps, or None when it is not a failure)
CASES = [
    # masked, and the output shows a failure
    ("npm test 2>&1 | tail -30", TAP_FAIL, "# fail 1"),
    ("pnpm build | head", "> build\n ERR_PNPM_RECURSIVE_RUN_FIRST_FAIL  app@1.0.0 build: `tsc`\n",
     "ERR_PNPM_RECURSIVE_RUN_FIRST_FAIL app@1.0.0 build: `tsc`"),
    ("npm test || true", "  3 passing (20ms)\n  1 failing\n\n  1) adds:\n", "1 failing"),
    ("cd web && npx jest 2>&1 | tail -5", "Tests:       2 failed, 10 passed, 12 total\n",
     "Tests: 2 failed, 10 passed, 12 total"),
    ("python -m unittest 2>&1 | tail -3", "Ran 4 tests in 0.01s\n\nFAILED (failures=2)\n", "FAILED (failures=2)"),
    ("python -m unittest; true", "Ran 4 tests in 0.01s\n\nFAILED (errors=1)\n", "FAILED (errors=1)"),
    ("pytest -q | tail -1", "1 failed, 7 passed in 0.12s\n", "1 failed, 7 passed in 0.12s"),
    ("npm run lint 2>&1 | grep -v warn", "npm ERR! missing script: lint\n", "npm ERR! missing script: lint"),
    ("yarn build | cat", "error Command failed with exit code 2.\n", "error Command failed with exit code 2."),
    ("node scripts/seed.js 2>&1 | tee seed.log",
     "node:internal/modules/cjs/loader:1080\nError: Cannot find module 'pg'\n", "Error: Cannot find module 'pg'"),
    ("python manage.py migrate 2>&1 | tail -20",
     "Traceback (most recent call last):\n  File \"manage.py\", line 3\n",
     "Traceback (most recent call last):"),
    ("make check | tail", "sh: tsc: command not found\nmake: *** [check] Error 127\n", "sh: tsc: command not found"),
    ("pnpm test | tail -5", " ELIFECYCLE  Test failed. See above for more details.\n",
     "ELIFECYCLE Test failed. See above for more details."),
    ("node app.js | head -3", "/app/app.js:3\n  const = 1\nSyntaxError: Unexpected token '='\n",
     "SyntaxError: Unexpected token '='"),
    ("go test ./... 2>&1 | sort", "ok  \tpkg/a\n--- FAIL: TestB\nFAIL\n2 failed\n", "2 failed"),
    # not masked: the exit status already told the truth, so PostToolUseFailure handles it
    ("npm test", TAP_FAIL, None),
    ("npm test && echo done", TAP_FAIL, None),
    ("npm test | node report.js", TAP_FAIL, None),
    # masked, but the output shows no failure
    ("npm test 2>&1 | tail -30", TAP_PASS, None),
    ("npx jest | tail -3", "Tests:       0 failed, 12 passed, 12 total\n", None),
    ("pytest -q | tail -1", "8 passed, 0 failed in 0.2s\n", None),
    ("npm test || true", "  4 passing (20ms)\n  0 failing\n", None),
    ("python -m unittest | tail -2", "Ran 4 tests\n\nOK\n", None),
    ("npm test | tail", "  it logs an Error: thrown on purpose\nok 1 - throws\n# fail 0\n", None),
    # trivial first commands never count, whatever the output says
    ("grep foo file | wc -l", "npm ERR! 3\n", None),
    ("cat build.log | tail -5", "Error: build failed\n", None),
    ("git log | head", "Error: something in a commit message\n", None),
    # the plugin's own commands never count
    ("nsit list | grep Error", "Error: never mentioned\n", None),
    (f"'{NSIT}' list | head", "1 failing\n", None),
]


class MaskedFailureTest(FailureTest):
    def masked(self, command: str, stdout: str = "", stderr: str = "", session: str = "sess-1", **response):
        tool_response = {"stdout": stdout, "stderr": stderr, "interrupted": False}
        tool_response.update(response)
        r = self.hook("post-tool-use", {"session_id": session, "hook_event_name": "PostToolUse",
                                        "tool_name": "Bash", "tool_input": {"command": command},
                                        "tool_response": tool_response})
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.errors_log(), "")
        return r


class DetectionTableTest(MaskedFailureTest):
    def test_each_case(self):
        self.assertGreaterEqual(len(CASES), 16)
        for i, (command, stdout, expected) in enumerate(CASES):
            session = f"t{i}"
            with self.subTest(command=command, output=stdout):
                self.masked(command, stdout, session=session)
                pending = self.session(session).get("pending_failures", [])
                if expected is None:
                    self.assertEqual(pending, [])
                else:
                    (failure,) = pending
                    self.assertEqual((failure["command"], failure["signature"]), (command, expected))


class SameAsARealFailureTest(MaskedFailureTest):
    def test_a_masked_failure_is_not_the_fix_for_an_earlier_failure(self):
        self.command_fails("npm test")
        self.masked("pnpm test 2>&1 | tail -30", TAP_FAIL)
        self.assertEqual(self.session().get("pending_lessons", []), [])
        self.assertEqual([p["command"] for p in self.session()["pending_failures"]],
                         ["npm test", "pnpm test 2>&1 | tail -30"])

    def test_counts_in_the_ledger_like_a_real_failure(self):
        self.masked("npm test 2>&1 | tail -30", TAP_FAIL, session="s1")
        self.masked("npm test 2>&1 | tail -30", TAP_FAIL, session="s2")
        (failure,) = self.failures()
        self.assertEqual((failure["signature"], failure["count"], failure["sessions"]), ("# fail 1", 2, ["s1", "s2"]))

    def test_reads_stderr_too(self):
        self.masked("npm run build 2>&1 | tail", "", "npm ERR! code ELIFECYCLE\n")
        self.assertEqual(self.session()["pending_failures"][0]["signature"], "npm ERR! code ELIFECYCLE")

    def test_an_interrupted_call_is_not_a_failure(self):
        self.masked("npm test | tail", TAP_FAIL, interrupted=True)
        self.assertEqual(self.session().get("pending_failures", []), [])

    def test_the_signature_is_redacted_and_capped(self):
        self.masked("npm test | tail", f"Error: auth failed for token {TOKEN} " + "x" * 400)
        signature = self.session()["pending_failures"][0]["signature"]
        self.assertNotIn(TOKEN, signature)
        self.assertNotIn(TOKEN, self.ledger_path.read_text())
        self.assertTrue(signature.startswith("Error: auth failed for token"))
        self.assertLessEqual(len(signature), 160)

    def test_a_masked_failure_a_lesson_covers_answers_with_the_lesson(self):
        self.masked("npm test 2>&1 | tail -30", TAP_FAIL)
        self.assertEqual(self.nsit("learn", "Run tests with npm run test:ci", "--why", "npm test needs a database",
                                   env={"NSIT_SESSION_ID": "sess-1"}).code, 0)
        r = self.masked("npm test 2>&1 | tail -30", TAP_FAIL, session="sess-2")
        context = r.json()["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Known: lesson r1: Run tests with npm run test:ci.", context)


class FailThenFixTest(MaskedFailureTest):
    def test_a_masked_failure_then_a_related_success_leaves_a_lesson_learn_records_from_the_failure(self):
        self.masked("npm test 2>&1 | tail -30", TAP_FAIL)
        self.masked("npm run test:ci 2>&1 | tail -30", TAP_PASS)
        (lesson,) = self.session()["pending_lessons"]
        self.assertEqual((lesson["failed"], lesson["signature"], lesson["fixed"]),
                         ("npm test 2>&1 | tail -30", "# fail 1", "npm run test:ci 2>&1 | tail -30"))
        r = self.nsit("learn", "Run the tests with npm run test:ci", "--why", "npm test fails without CI settings",
                      env={"NSIT_SESSION_ID": "sess-1"})
        self.assertEqual(r.code, 0, r)
        (rule,) = self.ledger()["rules"]
        self.assertEqual(rule["source"]["type"], "failure")
        self.assertEqual((rule["source"]["command"], rule["source"]["error"]), ("npm test 2>&1 | tail -30", "# fail 1"))
        self.assertEqual(self.session()["pending_lessons"], [])


class LongCommandSpeedTest(ProjectTest):
    """A Bash command of one 500,000-character word is handled well inside the 10 s hook timeout."""

    def test_every_bash_hook_handles_a_very_long_word_quickly(self):
        import time
        command = "echo " + "x" * 500_000
        events = {
            "pre-tool-use": {},
            "post-tool-use": {"tool_response": {"stdout": "", "stderr": ""}},
            "post-tool-use-failure": {"error": "Exit code 1\nboom"},
        }
        for event, extra in events.items():
            with self.subTest(event):
                start = time.monotonic()
                r = self.hook(event, {"tool_name": "Bash", "tool_input": {"command": command}, **extra})
                self.assertEqual(r.code, 0, r)
                self.assertLess(time.monotonic() - start, 2.0)
