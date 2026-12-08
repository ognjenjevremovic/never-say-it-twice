from __future__ import annotations

import json

from tests.support import ProjectTest

OFF = "never-say-it-twice is off: it needs python3 3.9 or later."


class MissingPythonTest(ProjectTest):
    env = {"NSIT_PYTHON": "/nonexistent/python3"}

    def test_session_start_warns_once_and_exits_zero(self):
        r = self.hook("session-start", env=self.env)
        self.assertEqual(r.code, 0)
        self.assertEqual(json.loads(r.out), {"systemMessage": OFF})
        self.assertEqual(r.out.count("\n"), 1)

    def test_other_hook_events_answer_nothing(self):
        for event in ("pre-tool-use", "user-prompt-submit", "post-tool-use",
                      "post-tool-use-failure", "stop"):
            r = self.hook(event, env=self.env)
            self.assertEqual((r.code, r.out), (0, ""), event)

    def test_cli_call_fails_with_the_sentence_on_stderr(self):
        r = self.nsit("list", env=self.env)
        self.assertEqual(r.code, 1)
        self.assertEqual(r.out, "")
        self.assertEqual(r.err.strip(), OFF)


class TooOldPythonTest(ProjectTest):
    def test_old_interpreter_is_treated_as_missing(self):
        # An interpreter that reports itself as 3.8 to the version check.
        fake = self.tmp / "python3.8"
        fake.write_text(
            "#!/bin/sh\n"
            'case "$*" in *version_info*) exit 1 ;; esac\n'
            'exec "$REAL_PYTHON" "$@"\n'
        )
        fake.chmod(0o755)
        import sys
        env = {"NSIT_PYTHON": str(fake), "REAL_PYTHON": sys.executable}
        r = self.hook("session-start", env=env)
        self.assertEqual((r.code, json.loads(r.out)), (0, {"systemMessage": OFF}))
        r = self.nsit("list", env=env)
        self.assertEqual((r.code, r.err.strip()), (1, OFF))
