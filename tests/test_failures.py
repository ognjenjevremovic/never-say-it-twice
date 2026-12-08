from __future__ import annotations

import json
import re
import subprocess

import sys

from tests.support import NSIT, REPO, CHECK_SECRET_RE, ProjectTest, base_env

sys.path.insert(0, str(REPO / "solution" / "lib"))
from nsit import paths  # noqa: E402
from nsit.features import failures as feature  # noqa: E402

# Built at runtime so this file never matches ./check's secret scan.
TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
PASSWORD_VALUE = "hunter2xyz"


class FailureTest(ProjectTest):
    def session(self, sid: str = "sess-1") -> dict:
        path = self.state_dir / "sessions" / f"{sid}.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def command_fails(self, command: str, error: str = "Exit code 1\nnpm ERR! missing script: test",
             session: str = "sess-1", **extra):
        payload = {"session_id": session, "hook_event_name": "PostToolUseFailure",
                   "tool_name": "Bash", "tool_input": {"command": command}, "error": error}
        payload.update(extra)
        r = self.hook("post-tool-use-failure", payload)
        self.assertEqual(r.code, 0, r)
        return r

    def work(self, command: str, session: str = "sess-1"):
        payload = {"session_id": session, "hook_event_name": "PostToolUse", "tool_name": "Bash",
                   "tool_input": {"command": command},
                   "tool_response": {"stdout": "ok", "stderr": "", "interrupted": False}}
        r = self.hook("post-tool-use", payload)
        self.assertEqual(r.code, 0, r)
        return r

    def failures(self) -> list:
        return self.ledger()["failures"] if self.ledger_path.exists() else []

    def errors_log(self) -> str:
        path = self.state_dir / "errors.log"
        return path.read_text() if path.exists() else ""


class RecordFailureTest(FailureTest):
    def test_keeps_command_and_signature_for_the_session_and_answers_nothing(self):
        r = self.command_fails("npm test", "Exit code 1\n\n  npm ERR! missing script: test  \nmore")
        self.assertEqual(r.out, "")
        (pending,) = self.session()["pending_failures"]
        self.assertEqual(pending["command"], "npm test")
        self.assertEqual(pending["signature"], "npm ERR! missing script: test")
        self.assertRegex(pending["at"], r"^\d{4}-\d\d-\d\dT")
        self.assertEqual(self.errors_log(), "")

    def test_signature_is_the_first_line_without_an_exit_code_line(self):
        self.command_fails("make", "make: *** No targets specified.\nStop.")
        self.assertEqual(self.session()["pending_failures"][0]["signature"],
                         "make: *** No targets specified.")

    def test_signature_and_command_are_capped(self):
        self.command_fails("pytest " + "a" * 300, "Exit code 2\n" + "E" * 400)
        pending = self.session()["pending_failures"][0]
        self.assertLessEqual(len(pending["command"]), 200)
        self.assertLessEqual(len(pending["signature"]), 160)
        self.assertTrue(pending["signature"].startswith("EEEE"))

    def test_counts_in_the_ledger_by_command_and_signature(self):
        self.command_fails("npm  test", session="s1")
        self.command_fails("npm test", session="s1")
        self.command_fails("npm test", session="s2")
        self.command_fails("npm test", "Exit code 1\nother error", session="s2")
        first, second = self.failures()
        self.assertEqual(first["command"], "npm test")
        self.assertEqual(first["signature"], "npm ERR! missing script: test")
        self.assertEqual(first["count"], 3)
        self.assertEqual(first["sessions"], ["s1", "s2"])
        self.assertRegex(first["last"], r"^\d{4}-\d\d-\d\dT")
        self.assertEqual((second["signature"], second["count"], second["sessions"]),
                         ("other error", 1, ["s2"]))

    def test_session_and_ledger_lists_are_capped(self):
        for i in range(12):
            self.command_fails(f"tool{i} run", session=f"s{i}")
        pending = self.session("s11")["pending_failures"]
        self.assertEqual(len(pending), 1)
        for i in range(12):
            self.command_fails(f"tool{i} run")
        self.assertEqual([p["command"] for p in self.session()["pending_failures"]],
                         [f"tool{i} run" for i in range(2, 12)])
        for i in range(12):
            self.command_fails("same cmd", session=f"x{i}")
        same = [f for f in self.failures() if f["command"] == "same cmd"][0]
        self.assertEqual(same["sessions"], [f"x{i}" for i in range(2, 12)])
        for i in range(60):
            self.command_fails(f"other{i}", session="s1")
        failures = self.failures()
        self.assertEqual(len(failures), 50)
        self.assertEqual(failures[-1]["command"], "other59")
        self.assertNotIn("tool0 run", [f["command"] for f in failures])

    def test_skips_interrupts_other_tools_and_the_plugins_own_commands(self):
        self.command_fails("npm test", is_interrupt=True)
        self.command_fails("npm test", tool_name="Edit")
        self.command_fails("nsit learn 'x' --why 'y'")
        self.command_fails(f"NSIT_SESSION_ID='sess-1' NSIT_PROJECT_DIR='{self.root}' '{NSIT}' learn 'x' --why 'y'")
        self.assertEqual(self.session().get("pending_failures", []), [])
        self.assertEqual(self.failures(), [])

    def test_a_chained_command_that_starts_with_nsit_is_still_kept(self):
        self.command_fails("nsit list && npm test")
        self.assertEqual([p["command"] for p in self.session()["pending_failures"]],
                         ["nsit list && npm test"])

    def test_no_secret_from_the_command_or_error_is_kept(self):
        command = f"curl -H 'Authorization: token {TOKEN}' https://api.example.com --password={PASSWORD_VALUE}"
        url = "postgres://admin" + ":" + PASSWORD_VALUE + "@db:5432"
        error = f"Exit code 22\ncurl: (22) 401 for {url} using {TOKEN}"
        self.command_fails(command, error)
        self.assertTrue(self.session()["pending_failures"])
        self.assertTrue(self.failures())
        for path in self.written_files():
            text = path.read_text(encoding="utf-8", errors="replace")
            self.assertNotIn(TOKEN, text, path)
            self.assertNotIn(PASSWORD_VALUE, text, path)
            self.assertIsNone(re.search(CHECK_SECRET_RE, text), path)


class PairFixTest(FailureTest):
    def test_related_success_moves_the_failure_to_pending_lessons(self):
        self.command_fails("npm test")
        self.command_fails("cargo build", "Exit code 101\nerror[E0425]")
        r = self.work("pnpm test")
        self.assertEqual(r.out, "")
        state = self.session()
        (lesson,) = state["pending_lessons"]
        self.assertRegex(lesson.pop("key"), r"^[0-9a-f]{16}$")
        self.assertEqual(lesson, {"failed": "npm test", "signature": "npm ERR! missing script: test",
                                  "fixed": "pnpm test"})
        self.assertEqual([p["command"] for p in state["pending_failures"]], ["cargo build"])

    def test_unrelated_or_trivial_success_leaves_the_failure_pending(self):
        self.command_fails("npm test")
        for command in ("pnpm lint", "ls test", "git status", "nsit list"):
            self.work(command)
        state = self.session()
        self.assertEqual(state.get("pending_lessons", []), [])
        self.assertEqual(len(state["pending_failures"]), 1)

    def test_pipeline_tails_and_cd_prefixes_do_not_decide_the_pair(self):
        self.command_fails("npm test 2>&1 | tail -20")
        self.work("cargo clippy 2>&1 | tail -20")
        self.assertEqual(self.session().get("pending_lessons", []), [])
        self.work("cd app && pnpm test")
        self.assertEqual(self.session()["pending_lessons"][0]["fixed"], "cd app && pnpm test")

    def test_the_same_command_working_later_needs_no_lesson(self):
        self.command_fails("npm test")
        self.work("npm  test")
        state = self.session()
        self.assertEqual(state.get("pending_lessons", []), [])
        self.assertEqual(state["pending_failures"], [])

    def test_a_fix_in_another_session_pairs_nothing(self):
        self.command_fails("npm test", session="s1")
        self.work("pnpm test", session="s2")
        self.assertEqual(self.session("s1").get("pending_lessons", []), [])
        self.assertEqual(self.session("s2").get("pending_lessons", []), [])

    def test_the_fixed_command_is_redacted(self):
        self.command_fails("npm publish")
        self.work(f"NPM_TOKEN={TOKEN} pnpm publish")
        raw = (self.state_dir / "sessions" / "sess-1.json").read_text()
        self.assertIn("pnpm publish", raw)
        self.assertNotIn(TOKEN, raw)


class PendingAccessorTest(FailureTest):
    """The public reads ISSUE-07's Stop gate uses."""

    def test_reads_pending_lessons_and_failures_and_clears_lessons(self):
        project = paths.Project(self.root)
        self.assertEqual((feature.pending_lessons(project, "sess-1"), feature.pending_failures(project, None)),
                         ([], []))
        self.command_fails("npm test")
        self.command_fails("git push", "Exit code 1\nrejected")
        self.work("pnpm test")
        (lesson,) = feature.pending_lessons(project, "sess-1")
        self.assertEqual((lesson["failed"], lesson["signature"], lesson["fixed"]),
                         ("npm test", "npm ERR! missing script: test", "pnpm test"))
        self.assertEqual([f["command"] for f in feature.pending_failures(project, "sess-1")], ["git push"])
        feature.clear_pending_lessons(project, "sess-1")
        self.assertEqual(feature.pending_lessons(project, "sess-1"), [])
        self.assertEqual(len(feature.pending_failures(project, "sess-1")), 1)


class LearnTest(FailureTest):
    def learn(self, *args, session: str | None = "sess-1"):
        env = {"NSIT_SESSION_ID": session} if session else None
        return self.nsit("learn", *args, env=env)

    def test_learn_after_a_fix_records_the_failure_as_its_source(self):
        self.command_fails("npm test")
        self.work("pnpm test")
        r = self.learn("Run tests with pnpm test", "--why", "npm test fails: no test script for npm")
        self.assertEqual(r.code, 0, r)
        (rule,) = self.ledger()["rules"]
        self.assertEqual(rule["kind"], "lesson")
        self.assertEqual(rule["by"], "Claude (learned from a failed command)")
        self.assertEqual(rule["source"].pop("command_key"), self.ledger()["failures"][0]["key"])
        self.assertEqual(rule["source"], {"type": "failure", "session": "sess-1", "command": "npm test",
                                          "error": "npm ERR! missing script: test", "fixed": "pnpm test"})
        text = self.rule_file.read_text()
        self.assertIn("## Learned from failures\n\n- Run tests with pnpm test. Why: npm test fails", text)
        self.assertIn("learned from a failed command) [r1]", text)
        self.assertNotIn("## Rules", text)
        self.assertIn("r1", r.out)
        self.assertEqual(self.session()["pending_lessons"], [])

    def test_learn_takes_the_newest_pending_failure_without_a_fix(self):
        self.command_fails("npm test")
        self.command_fails("make deploy", "Exit code 2\nmake: *** No rule to make target 'deploy'.")
        self.learn("Deploy with scripts/deploy.sh", "--why", "there is no make deploy", "--by", "Grace")
        rule = self.ledger()["rules"][0]
        self.assertEqual(rule["by"], "Grace")
        self.assertEqual(rule["source"]["command"], "make deploy")
        self.assertEqual([p["command"] for p in self.session()["pending_failures"]], ["npm test"])

    def test_learn_without_a_failure_is_a_chat_lesson(self):
        r = self.learn("Use pnpm", "--why", "npm breaks the lockfile", session=None)
        self.assertEqual(r.code, 0, r)
        rule = self.ledger()["rules"][0]
        self.assertEqual(rule["source"], {"type": "chat", "session": None})
        self.assertEqual(rule["by"], "Claude")
        self.assertIn("## Learned from failures", self.rule_file.read_text())
        self.assertIn("(Claude, ", self.rule_file.read_text())

    def test_learn_help_states_its_own_default_for_by(self):
        lines = self.nsit("help").out.splitlines()
        learn = lines.index(next(l for l in lines if l.startswith("nsit learn ")))
        by = next(l for l in lines[learn:] if l.strip().startswith("--by WHO"))
        self.assertIn("default: Claude", by)
        self.assertIn("learned from a failed command", by)

    def test_learn_needs_text_and_why(self):
        for args in (("Use pnpm",), ("  ", "--why", "x"), ()):
            self.assertEqual(self.learn(*args).code, 2, args)
        self.assertFalse(self.ledger_path.exists())

    def test_learn_is_listed_in_help(self):
        self.assertIn("nsit learn WHAT_WORKS --why WHAT_FAILED", self.nsit("help").out)

    def test_learn_takes_the_pending_failure_its_words_name_not_the_newest(self):
        self.command_fails("npm test")
        self.command_fails("git push", "Exit code 1\nrejected: non-fast-forward")
        self.learn("Run tests with pnpm test", "--why", "npm has no test script")
        self.assertEqual(self.ledger()["rules"][0]["source"]["command"], "npm test")
        self.assertEqual([p["command"] for p in self.session()["pending_failures"]], ["git push"])

    def test_learn_with_no_shared_word_uses_the_only_pending_failure(self):
        self.command_fails("git push", "Exit code 1\nrejected: non-fast-forward")
        self.learn("Pull with rebase first", "--why", "the remote moved on")
        self.assertEqual(self.ledger()["rules"][0]["source"]["command"], "git push")

    def test_learn_with_no_shared_word_and_several_pending_is_a_chat_lesson_that_denies_nothing(self):
        self.command_fails("npm test")
        self.command_fails("git push", "Exit code 1\nrejected: non-fast-forward")
        self.learn("Use the staging database for migrations", "--why", "prod is read-only")
        self.assertEqual(self.ledger()["rules"][0]["source"], {"type": "chat", "session": "sess-1"})
        self.assertEqual(self.session()["pending_lessons"], [])
        for command in ("npm test", "git push"):
            r = self.hook("pre-tool-use", self.bash_event(command, session="other"))
            self.assertEqual(r.out, "", command)

    def test_failed_names_the_command_explicitly(self):
        self.command_fails("npm test")
        self.command_fails("git push", "Exit code 1\nrejected: non-fast-forward")
        r = self.learn("Pull with rebase first", "--why", "the remote moved on", "--failed", "git  push")
        self.assertEqual(r.code, 0, r)
        source = self.ledger()["rules"][0]["source"]
        self.assertRegex(source.pop("command_key"), r"^[0-9a-f]{16}$")
        self.assertEqual(source,
                         {"type": "failure", "session": "sess-1", "command": "git push",
                          "error": "rejected: non-fast-forward"})
        self.assertEqual([p["command"] for p in self.session()["pending_failures"]], ["npm test"])

    def test_failed_is_validated(self):
        self.command_fails("npm test")
        for failed in ("make deploy", "   ", "npm test\nrm -rf /"):
            r = self.learn("Use pnpm", "--why", "x", "--failed", failed)
            self.assertEqual(r.code, 2, (failed, r))
            self.assertIn("--failed", r.err)
        for failed in ("npm test\nrm -rf /", "npm test\x1b[2K", "npm test\r"):
            r = self.learn("Use pnpm", "--why", "x", "--failed", failed)
            self.assertIn("one line", r.err, repr(failed))
        self.assertEqual(self.ledger()["rules"], [])

    def test_failed_is_redacted_before_it_is_matched_and_kept(self):
        command = f"NPM_TOKEN={TOKEN} npm publish"
        self.command_fails(command, "Exit code 1\nE403 forbidden")
        self.command_fails("git push", "Exit code 1\nrejected")
        r = self.learn("Publish from CI", "--why", "local publishing is refused", "--failed", command)
        self.assertEqual(r.code, 0, r)
        source = self.ledger()["rules"][0]["source"]
        self.assertEqual(source["error"], "E403 forbidden")
        self.assertNotIn(TOKEN, json.dumps(self.ledger()))
        self.assertIn("npm publish", source["command"])

    def test_approved_learn_runs_and_its_own_events_are_never_failures(self):
        self.command_fails("npm test")
        self.work("pnpm test")
        approved = self.hook("pre-tool-use", self.bash_event(
            "nsit learn 'Run tests with pnpm test' --why 'npm test has no script'"))
        command = approved.json()["hookSpecificOutput"]["updatedInput"]["command"]
        out = subprocess.run(["bash", "-c", command], cwd=str(self.tmp), env=base_env(),
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.ledger()["rules"][0]["source"]["command"], "npm test")
        self.command_fails(command, "Exit code 3\nrefused")
        self.work(command)
        state = self.session()
        self.assertEqual((state["pending_failures"], state["pending_lessons"]), ([], []))
        self.assertEqual(self.ledger()["failures"], [
            f for f in self.ledger()["failures"] if f["command"] == "npm test"])


class RecurrenceTest(FailureTest):
    def setUp(self):
        super().setUp()
        self.command_fails("npm test")
        self.work("pnpm test")
        self.nsit("learn", "Run tests with pnpm test", "--why", "npm has no test script here",
                  env={"NSIT_SESSION_ID": "sess-1"})

    def attempt(self, command: str, session: str = "sess-1") -> dict:
        event = self.bash_event(command, session=session)
        r = self.hook("pre-tool-use", event)
        self.assertEqual(r.code, 0, r)
        return r.json()["hookSpecificOutput"] if r.out else {}

    def test_repeat_is_denied_once_per_session_with_the_lesson(self):
        first = self.attempt("npm   test", session="sess-2")
        self.assertEqual(first["permissionDecision"], "deny")
        self.assertEqual(first["permissionDecisionReason"],
                         "This command failed here before (npm ERR! missing script: test). "
                         "Lesson r1: Run tests with pnpm test. Why: npm has no test script here. "
                         "Run it again unchanged if you are sure it applies now.")
        self.assertEqual(self.attempt("npm test", session="sess-2"), {})
        self.assertEqual(self.attempt("npm test", session="sess-3")["permissionDecision"], "deny")

    def test_other_commands_and_ended_lessons_are_not_denied(self):
        self.assertEqual(self.attempt("cargo build"), {})
        self.assertEqual(self.attempt("pnpm test"), {})
        data = self.ledger()
        data["rules"][0]["status"] = "ended"
        self.ledger_path.write_text(json.dumps(data))
        self.assertEqual(self.attempt("npm test", session="sess-4"), {})

    def test_a_failure_a_lesson_covers_answers_with_the_lesson(self):
        r = self.command_fails("npm test", session="sess-5")
        self.assertEqual(r.json()["hookSpecificOutput"],
                         {"hookEventName": "PostToolUseFailure",
                          "additionalContext": "Known: lesson r1: Run tests with pnpm test."})
        self.assertEqual(self.command_fails("cargo test", session="sess-5").out, "")


class RelatedCommandLessonTest(FailureTest):
    """A lesson from a failure comes before a related command too, once per session, unless the command
    already follows it (the final e2e run, long-run L6)."""

    def lesson(self, failed: str, fixed: str, text: str, why: str):
        self.command_fails(failed, "Exit code 1\n# fail 1")
        self.work(fixed)
        r = self.nsit("learn", text, "--why", why, env={"NSIT_SESSION_ID": "sess-1"})
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.ledger()["rules"][-1]["source"]["fixed"], fixed)

    def attempt(self, command: str, session: str) -> dict:
        r = self.hook("pre-tool-use", self.bash_event(command, session=session))
        self.assertEqual(r.code, 0, r)
        return r.json()["hookSpecificOutput"] if r.out else {}

    def test_a_related_command_is_denied_once_per_session_with_the_lesson(self):
        self.lesson("pnpm test", "TZ=UTC pnpm test", "Run the tests with TZ=UTC", "pnpm test fails outside UTC")
        first = self.attempt("pnpm test --reporter=dot 2>&1 | tail -40", "s2")
        self.assertEqual(first["permissionDecision"], "deny")
        self.assertEqual(first["permissionDecisionReason"],
                         "A related command failed here before (`pnpm test`: # fail 1). "
                         "Lesson r1: Run the tests with TZ=UTC. Why: pnpm test fails outside UTC. "
                         "Run it again unchanged if you are sure it applies now.")
        self.assertEqual(self.attempt("pnpm test --reporter=dot 2>&1 | tail -40", "s2"), {})
        self.assertEqual(self.attempt("pnpm run test", "s2"), {})
        self.assertEqual(self.attempt("pnpm test", "s2"), {})

    def test_a_command_that_follows_the_lesson_is_never_denied(self):
        self.lesson("pnpm test", "TZ=UTC pnpm test", "Run the tests with TZ=UTC", "pnpm test fails outside UTC")
        for command in ("TZ=UTC pnpm test --reporter=dot", "cd app && TZ=UTC pnpm test 2>&1 | tail -20",
                        "TZ=UTC pnpm test"):
            with self.subTest(command):
                self.assertEqual(self.attempt(command, "s3"), {})
        self.assertEqual(self.attempt("pnpm test", "s3")["permissionDecision"], "deny")

    def test_a_script_variant_fix_is_followed_by_any_runner(self):
        self.lesson("npm test", "npm run test:ci", "Run the tests with npm run test:ci", "npm test fails outside UTC")
        for command in ("pnpm test:ci", "npm run test:ci -- --watch", "yarn test:ci"):
            with self.subTest(command):
                self.assertEqual(self.attempt(command, "s4"), {})
        self.assertEqual(self.attempt("npm test -- --watch", "s4")["permissionDecision"], "deny")

    def test_learn_failed_keeps_the_fix_and_the_fix_is_never_denied(self):
        self.command_fails("npm test", "Exit code 1\n# fail 1")
        self.work("npm run test:ci")
        r = self.nsit("learn", "Run the tests with npm run test:ci.", "--why", "npm test fails outside UTC",
                      "--failed", "npm test", env={"NSIT_SESSION_ID": "sess-1"})
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.ledger()["rules"][-1]["source"]["fixed"], "npm run test:ci")
        for command in ("npm run test:ci", "npm run test:ci -- --reporter dot"):
            with self.subTest(command):
                self.assertEqual(self.attempt(command, "s6"), {})
        self.assertEqual(self.attempt("npm test -- --grep hours", "s6")["permissionDecision"], "deny")

    def test_a_word_only_the_lesson_names_does_not_exempt_a_command_when_a_fix_is_kept(self):
        self.lesson("pnpm test", "TZ=UTC pnpm test", "Run the date tests with TZ=UTC pnpm test.",
                    "the date tests fail outside UTC")
        self.assertEqual(self.attempt("pnpm test date", "s8")["permissionDecision"], "deny")
        self.assertEqual(self.attempt("TZ=UTC pnpm test date", "s9"), {})

    def test_a_command_the_lesson_names_is_never_denied_even_without_a_kept_fix(self):
        self.command_fails("npm test", "Exit code 1\n# fail 1", session="old")
        self.command_fails("npm test", "Exit code 1\n# fail 1", session="older")
        r = self.nsit("learn", "Run the tests with npm run test:ci.", "--why", "npm test fails outside UTC",
                      "--failed", "npm test", env={"NSIT_SESSION_ID": "sess-9"})
        self.assertEqual(r.code, 0, r)
        self.assertNotIn("fixed", self.ledger()["rules"][-1]["source"])
        for command in ("npm run test:ci", "pnpm test:ci -- --reporter dot"):
            with self.subTest(command):
                self.assertEqual(self.attempt(command, "s7"), {})
        self.assertEqual(self.attempt("npm test -- --grep hours", "s7")["permissionDecision"], "deny")

    def test_unrelated_and_trivial_commands_are_not_denied(self):
        self.lesson("pnpm test", "TZ=UTC pnpm test", "Run the tests with TZ=UTC", "pnpm test fails outside UTC")
        for command in ("cargo build", "git status", "ls test", "pnpm lint"):
            with self.subTest(command):
                self.assertEqual(self.attempt(command, "s5"), {})


class DifferentCommandsStayDifferentTest(FailureTest):
    """A resource name after a secret word is not redacted, so two commands never share a key (REVIEW-12 P3)."""

    def test_a_lesson_from_one_secret_name_does_not_claim_another(self):
        self.command_fails("kubectl get secret app1-tls -o yaml", "Exit code 1\nError from server (NotFound)")
        r = self.nsit("learn", "Create the TLS secret first", "--why", "it is not there yet",
                      "--failed", "kubectl get secret app1-tls -o yaml", env={"NSIT_SESSION_ID": "sess-1"})
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.ledger()["rules"][0]["source"]["command"], "kubectl get secret app1-tls -o yaml")
        r = self.hook("pre-tool-use", self.bash_event("kubectl get secret billing2-db -o yaml", session="s2"))
        reason = r.json()["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertTrue(reason.startswith("A related command failed here before"), reason)


class ManyLessonsSpeedTest(FailureTest):
    """50 lessons and a long command: the lesson gate reads each lesson's words once (REVIEW-12 P4)."""

    def test_the_lesson_gate_stays_fast(self):
        import time
        for k in range(50):
            self.command_fails(f"npm test --shard={k}", "Exit code 1\n# fail 1", session="old")
            r = self.nsit("learn", f"Run shard {k} with w{k * 7} set", "--why", f"shard {k} needs it",
                          "--failed", f"npm test --shard={k}", "--force-new")
            self.assertEqual(r.code, 0, r)
        command = "npm test " + " ".join(f"w{i}" for i in range(20_000))
        start = time.monotonic()
        r = self.hook("pre-tool-use", self.bash_event(command, session="new"))
        elapsed = time.monotonic() - start
        self.assertEqual((r.code, r.out), (0, ""))
        self.assertLess(elapsed, 1.5)


class LongCommandTest(FailureTest):
    PREFIX = "docker run --rm -v /src:/src -w /src " + "-e FLAG_NUMBER_X=1 " * 12 + "node:20 pnpm run test:unit -- "

    def test_long_commands_that_differ_after_the_cap_are_different_failures(self):
        shard1, shard3 = self.PREFIX + "--shard=1/4", self.PREFIX + "--shard=3/4"
        self.assertGreater(len(self.PREFIX), 200)
        self.command_fails(shard1, session="s1")
        self.command_fails(shard3, session="s1")
        self.assertEqual(len(self.failures()), 2)
        self.assertEqual(len(self.session("s1")["pending_failures"]), 2)
        r = self.nsit("learn", "Run shard 1 with more memory", "--why", "it runs out of memory",
                      "--failed", shard1, env={"NSIT_SESSION_ID": "s1"})
        self.assertEqual(r.code, 0, r)
        self.assertEqual(len(self.session("s1")["pending_failures"]), 1)
        third = self.hook("pre-tool-use", self.bash_event(shard3, session="s2"))
        self.assertIn("A related command failed here before",
                      third.json()["hookSpecificOutput"]["permissionDecisionReason"])
        first = self.hook("pre-tool-use", self.bash_event(shard1, session="s3"))
        self.assertIn("This command failed here before",
                      first.json()["hookSpecificOutput"]["permissionDecisionReason"])


class RepeatedFailureNoticeTest(FailureTest):
    def start(self) -> str:
        r = self.hook("session-start", {"session_id": "new", "hook_event_name": "SessionStart",
                                        "source": "startup"})
        self.assertEqual(r.code, 0, r)
        return r.json()["hookSpecificOutput"]["additionalContext"]

    NOTICE = ("`npm test` failed in 2 sessions (npm ERR! missing script: test) and no lesson explains it. "
              "When you find how it works here, record it with "
              "nsit learn '<what works>' --why '<what failed>' --failed 'npm test'.")

    def two_sessions_fail(self):
        for sid in ("s1", "s2"):
            self.command_fails("npm test", session=sid)
            self.command_fails("git push", "Exit code 1\nrejected: non-fast-forward", session=sid)

    def test_two_sessions_failing_without_a_lesson_are_reported_until_learned(self):
        self.command_fails("npm test", session="s1")
        self.assertNotIn("failed in", self.start())
        self.command_fails("npm test", session="s1")
        self.assertNotIn("failed in", self.start())
        self.command_fails("npm test", session="s2")
        self.assertIn(self.NOTICE, self.start())
        self.nsit("learn", "Run tests with pnpm test", "--why", "npm has no test script",
                  env={"NSIT_SESSION_ID": "s2"})
        self.assertNotIn("failed in", self.start())

    def test_a_lesson_learned_in_the_session_that_shows_the_notice_stops_it(self):
        self.two_sessions_fail()
        self.assertIn(self.NOTICE, self.start())
        r = self.nsit("learn", "Run tests with pnpm test", "--why", "npm has no test script",
                      env={"NSIT_SESSION_ID": "new"})
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.ledger()["rules"][0]["source"]["command"], "npm test")
        notices = self.start()
        self.assertNotIn("`npm test` failed", notices)
        self.assertIn("`git push` failed", notices)

    def test_failed_from_the_notice_stops_it(self):
        self.two_sessions_fail()
        self.start()
        r = self.nsit("learn", "Pull with rebase first", "--why", "the remote moves on",
                      "--failed", "git push", env={"NSIT_SESSION_ID": "fresh"})
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.ledger()["rules"][0]["source"]["error"], "rejected: non-fast-forward")
        self.assertNotIn("`git push` failed", self.start())

    def test_at_most_three_are_reported(self):
        for i in range(5):
            for sid in ("s1", "s2"):
                self.command_fails(f"tool{i} check", session=sid)
        self.assertEqual(self.start().count("no lesson explains it"), 3)
