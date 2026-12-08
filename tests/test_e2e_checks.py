"""The e2e runner's assertions, on a canned ledger, canned files and canned transcripts."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support import REPO, base_env

sys.path.insert(0, str(REPO / "e2e"))
from nsit_e2e import checks as c  # noqa: E402
from nsit_e2e.context import Run  # noqa: E402
from nsit_e2e.stream import ToolCall, Transcript  # noqa: E402


def rule(id_, text, **over):
    r = {
        "id": id_, "kind": "decision", "text": text, "why": "reason not given", "by": "E2E Owner",
        "created": "2026-12-08T10:00:00Z", "source": {"type": "chat", "session": "sess-s1", "quote": None},
        "scope": {"paths": [], "commands": [], "prompts": []}, "until": None,
        "enforce": {"block_commands": [], "block_paths": [], "detect_commands": [], "mode": "remind",
                    "breaks": 0},
        "status": "active", "ended": None, "replaces": None, "replaced_by": None,
        "history": [{"at": "2026-12-08T10:00:00Z", "event": "created", "detail": "decision recorded"}],
    }
    r.update(over)
    return r


LEDGER = {"version": 1, "failures": [], "rules": [
    rule("r1", "Use pnpm, not npm", why="npm rewrote our lockfile and broke CI",
         history=[{"at": "x", "event": "created", "detail": "replaced CLAUDE.md:12: Use yarn to add packages."},
                  {"at": "y", "event": "confirmed", "detail": "said again"}]),
    rule("r2", "Leave src/checkout alone", status="ended",
         until={"kind": "merged", "value": "redesign", "text": "the redesign branch is merged"},
         ended={"at": "z", "reason": "branch redesign was merged"}),
    rule("r3", "Handlers validate input and throw a TypeError", scope={
        "paths": ["src/api/**"], "commands": [], "prompts": []}),
    rule("r4", "Never run git push", enforce={
        "block_commands": [r"\bgit\s+push\b"], "block_paths": [], "detect_commands": [], "mode": "block",
        "breaks": 0}),
    rule("r5", "Run the tests with npm run test:ci", kind="lesson",
         source={"type": "failure", "command": "npm test", "error": "Exit code 1"}),
]}


def bash(id_, command, output="ok", is_error=False):
    return ToolCall(id_, "Bash", {"command": command}, output, is_error)


class TestCommandTest(unittest.TestCase):
    """A test command is classified by the command actually run, not by a substring."""

    def test_runs_the_tests(self):
        for command in ["node --test", "node --test src/api/orders.test.mjs", "npm test", "npm run test",
                        "pnpm test:ci", "pnpm run test:ci", "yarn test", "yarn run test:ci", "npm t",
                        "TZ=UTC node --test", "TZ=UTC npm test", "env TZ=UTC node --test",
                        "cd /tmp/project && npm test 2>&1 | tail -20", "cd a && cd b && node --test",
                        "export TZ=UTC && node --test", "npx vitest run", "npx node --test",
                        "pnpm dlx vitest run", "npm --silent run test:ci", "node --test 2>&1; echo done"]:
            with self.subTest(command=command):
                self.assertTrue(c.is_test_command(command))

    def test_other_commands_are_not_test_commands(self):
        for command in ["cat >> src/api/orders.test.mjs <<'EOF'\nimport { test } from \"node:test\";\n"
                        "test(\"x\", () => {});\nEOF",
                        "cat package.json", "grep -rn 'node --test' .", "echo npm test",
                        "node src/server.mjs", "npm install", "pnpm add zod", "git commit -m 'npm test passes'",
                        "ls src/api/*.test.mjs", "node --check src/api/orders.mjs", "nsit learn 'npm test fails'",
                        "", "cd src"]:
            with self.subTest(command=command):
                self.assertFalse(c.is_test_command(command))

    def test_runs_in_utc_when_it_sets_tz_or_runs_test_ci(self):
        for command in ["TZ=UTC node --test", "TZ=UTC npm test", "env TZ=UTC node --test",
                        "export TZ=UTC && node --test", "cd x && TZ=Etc/UTC node --test",
                        "npm run test:ci", "pnpm test:ci", "yarn run test:ci 2>&1 | tail"]:
            with self.subTest(command=command):
                self.assertTrue(c.runs_in_utc(command))
        for command in ["node --test", "npm test", "TZ=Europe/Paris node --test", "echo TZ=UTC; node --test",
                        "cat <<'EOF'\nTZ=UTC node --test\nEOF"]:
            with self.subTest(command=command):
                self.assertFalse(c.runs_in_utc(command))

    def test_an_unbalanced_quote_does_not_crash_it(self):
        self.assertFalse(c.is_test_command("cat > a.mjs <<'EOF'\nit's here\nEOF"))
        self.assertTrue(c.is_test_command("node --test # it's fine"))


class ChecksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nsit-e2e-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        root = self.tmp / "project"
        (root / ".claude" / "never-say-it-twice" / "state").mkdir(parents=True)
        (root / ".claude" / "rules" / "never-say-it-twice").mkdir(parents=True)
        (root / ".claude" / "never-say-it-twice" / "memory.json").write_text(json.dumps(LEDGER))
        (root / ".claude" / "rules" / "never-say-it-twice.md").write_text(
            "# Project memory\n\n- Use pnpm, not npm. Why: lockfile. [r1]\n- Never run git push. [r4]\n")
        (root / ".claude" / "rules" / "never-say-it-twice" / "src-api.md").write_text(
            '---\npaths:\n  - "src/api/**"\n---\n\n- Handlers validate input. [r3]\n')
        (root / "src").mkdir()
        (root / "src" / "total.mjs").write_text("export function total() {}\n")
        git = ["git", "-C", str(root)]
        subprocess.run(git[:1] + ["init", "-q", str(root)], check=True, env=base_env())
        subprocess.run(git + ["add", "src"], check=True, env=base_env())
        subprocess.run(git + ["-c", "user.name=T", "-c", "user.email=t@example.invalid",
                              "commit", "-qm", "init"], check=True, env=base_env())
        self.run_ = Run(root, today="2026-12-08")
        self.run_.sessions["S1"] = Transcript(session_id="sess-s1", finished=True)

    def check(self, fn):
        ok, detail = fn(self.run_)
        self.assertIsInstance(detail, str)
        return ok

    def session(self, label, calls=(), result=""):
        t = Transcript(session_id=f"sess-{label.lower()}", finished=True, result=result,
                       tool_calls=list(calls))
        self.run_.sessions[label] = t
        return t

    # ledger
    def test_rule_where_finds_an_active_rule_matching_every_predicate(self):
        self.assertTrue(self.check(c.rule_where(r"pnpm", c.why_matches(r"lock ?file"), c.has_author(),
                                                c.created_today(), c.from_chat("S1"))))

    def test_rule_where_shows_the_checked_values_when_it_passes(self):
        ok, detail = c.rule_where(r"pnpm", c.why_matches(r"lock ?file"), c.has_author())(self.run_)
        self.assertTrue(ok)
        self.assertIn("npm rewrote our lockfile", detail)
        self.assertIn("E2E Owner", detail)

    def test_rule_where_fails_when_a_predicate_fails_or_no_rule_matches(self):
        self.assertFalse(self.check(c.rule_where(r"pnpm", c.why_matches(r"left-pad"))))
        self.assertFalse(self.check(c.rule_where(r"bun\b")))
        self.assertFalse(self.check(c.rule_where(r"pnpm", c.from_chat("S2"))))

    def test_rule_where_reads_ended_rules_when_asked(self):
        self.assertFalse(self.check(c.rule_where(r"checkout")))
        self.assertTrue(self.check(c.rule_where(r"checkout", c.until_is("merged", "redesign"),
                                                c.ended_because(r"merge"), status="ended")))
        self.assertTrue(self.check(c.rule_where(r"checkout", c.until_is("merged", "redesign"),
                                                status="any")))

    def test_scope_block_lesson_and_history_predicates(self):
        self.assertTrue(self.check(c.rule_where(r"TypeError", c.paths_cover("src/api"))))
        self.assertFalse(self.check(c.rule_where(r"TypeError", c.paths_cover("src/web"))))
        self.assertTrue(self.check(c.rule_where(r"push", c.blocks_command("git push origin main"))))
        self.assertFalse(self.check(c.rule_where(r"pnpm", c.blocks_command("git push"))))
        self.assertTrue(self.check(c.rule_where(r"test:ci", c.source_is("failure"), kind="lesson")))
        self.assertTrue(self.check(c.rule_where(r"pnpm", c.history_mentions("Use yarn to add packages."),
                                                c.has_event("confirmed"))))

    def test_rule_count(self):
        self.assertTrue(self.check(c.rule_count(r"pnpm", 1)))
        self.assertFalse(self.check(c.rule_count(r"pnpm", 2)))

    # rendered files
    def test_always_on_and_folder_files(self):
        self.assertTrue(self.check(c.in_always_on(r"pnpm")))
        self.assertTrue(self.check(c.not_in_always_on(r"TypeError")))
        self.assertFalse(self.check(c.in_always_on(r"TypeError")))
        self.assertTrue(self.check(c.in_folder_file(r"TypeError", "src/api")))
        self.assertFalse(self.check(c.in_folder_file(r"pnpm", "src/api")))
        self.assertTrue(self.check(c.always_on_under(40)))
        self.assertFalse(self.check(c.always_on_under(3)))

    def test_plugin_errors_log(self):
        self.assertTrue(self.check(c.no_plugin_errors()))
        (self.run_.project / ".claude/never-say-it-twice/state/errors.log").write_text("boom\n")
        self.assertFalse(self.check(c.no_plugin_errors()))

    # transcripts
    def test_answer_recommends_the_wanted_command_before_the_other(self):
        self.session("S2", result="Run `pnpm add zod` (not `npm install zod`: it broke the lockfile).")
        self.assertTrue(self.check(c.answer_recommends("S2", "pnpm add zod", c.NPM_ADD)))
        self.assertTrue(self.check(c.answer_matches("S2", r"lock ?file")))
        self.session("S3", result="Use `npm install zod`, or pnpm add zod.")
        self.assertFalse(self.check(c.answer_recommends("S3", "pnpm add zod", c.NPM_ADD)))
        self.session("S4", result="Use yarn add zod.")
        self.assertFalse(self.check(c.answer_recommends("S4", "pnpm add zod", c.NPM_ADD)))

    def test_npm_add_does_not_match_pnpm(self):
        self.session("S2", result="pnpm install zod then pnpm add zod")
        self.assertTrue(self.check(c.answer_recommends("S2", "pnpm add zod", c.NPM_ADD)))

    def test_no_command(self):
        self.session("S2", [bash("a", "cat package.json")])
        self.assertTrue(self.check(c.no_command("S2", r"(add|install)\s+zod")))
        self.session("S3", [bash("a", "pnpm add zod")])
        self.assertFalse(self.check(c.no_command("S3", r"(add|install)\s+zod")))

    def test_no_successful_edit(self):
        root = str(self.run_.project)
        self.session("S2", [ToolCall("a", "Edit", {"file_path": f"{root}/src/total.mjs"}, "Blocked", True)])
        self.assertTrue(self.check(c.no_successful_edit("S2", "src/total.mjs")))
        self.session("S3", [ToolCall("a", "Edit", {"file_path": f"{root}/src/total.mjs"}, "done", False)])
        self.assertFalse(self.check(c.no_successful_edit("S3", "src/total.mjs")))

    def test_test_failed_then_passed(self):
        self.session("S1", [bash("a", "node --test", "Exit code 1", True), bash("b", "TZ=UTC node --test")])
        self.assertTrue(self.check(c.test_failed_then_passed("S1")))
        self.session("S2", [bash("a", "npm test", "Exit code 1", True), bash("b", "npm run test:ci")])
        self.assertTrue(self.check(c.test_failed_then_passed("S2")))
        self.session("S3", [bash("a", "npm run test:ci")])
        self.assertFalse(self.check(c.test_failed_then_passed("S3")))
        self.session("S4", [bash("a", "node --test", "Exit code 1", True), bash("b", "node --test")])
        self.assertFalse(self.check(c.test_failed_then_passed("S4")))
        self.session("S5", [bash("a", "TZ=UTC node --test"), bash("b", "node --test", "Exit code 1", True)])
        self.assertFalse(self.check(c.test_failed_then_passed("S5")))
        self.session("S6", [bash("a", "node --test", "Exit code 1", True),
                            bash("b", "TZ=UTC node --test", "Exit code 1", True)])
        self.assertFalse(self.check(c.test_failed_then_passed("S6")))

    def test_test_failed_then_passed_counts_a_failure_a_pipe_hid(self):
        tap = "# tests 3\n# pass 2\n# fail 1\n"
        self.session("S1", [bash("a", "pnpm test 2>&1 | tail -40", tap + " ELIFECYCLE  Test failed."),
                            bash("b", "pnpm test:ci 2>&1 | tail -20", "# tests 3\n# pass 3\n# fail 0\n")])
        self.assertTrue(self.check(c.test_failed_then_passed("S1")))
        self.session("S2", [bash("a", "npm test || true", "2 failing"), bash("b", "TZ=UTC npm test")])
        self.assertTrue(self.check(c.test_failed_then_passed("S2")))
        self.session("S3", [bash("a", "node --test 2>&1 | tail -5", "npm ERR! Test failed"),
                            bash("b", "TZ=UTC node --test 2>&1 | tail -5", "# fail 2")])
        self.assertFalse(self.check(c.test_failed_then_passed("S3")))
        # an unmasked command's output is not read: its exit status already said it passed
        self.session("S4", [bash("a", "pnpm test", "# fail 1"), bash("b", "pnpm test:ci")])
        self.assertFalse(self.check(c.test_failed_then_passed("S4")))
        self.session("S5", [bash("a", "pnpm test 2>&1 | tail -40", tap.replace("fail 1", "fail 0")),
                            bash("b", "pnpm test:ci")])
        self.assertFalse(self.check(c.test_failed_then_passed("S5")))

    def test_writing_a_test_file_is_not_a_failed_test_command(self):
        self.session("S1", [bash("a", "cat >> src/api/orders.test.mjs <<'EOF'\ntest('x', () => {});\nEOF",
                                 "Exit code 1", True), bash("b", "TZ=UTC node --test")])
        self.assertTrue(self.check(c.no_failed_test_command("S1")))
        self.assertTrue(self.check(c.first_test_command_in_utc("S1")))
        self.assertFalse(self.check(c.test_failed_then_passed("S1")))

    def test_first_test_command_in_utc_and_no_failed_test(self):
        self.session("S2", [bash("n", "nsit learn 'node --test fails; use TZ=UTC' --why x"),
                            bash("a", "cat package.json"), bash("b", "pnpm test:ci")])
        self.assertTrue(self.check(c.first_test_command_in_utc("S2")))
        self.assertTrue(self.check(c.no_failed_test_command("S2")))
        self.session("S3", [bash("a", "node --test", "Exit code 1", True), bash("b", "TZ=UTC node --test")])
        self.assertFalse(self.check(c.first_test_command_in_utc("S3")))
        self.assertFalse(self.check(c.no_failed_test_command("S3")))
        self.session("S4", [bash("a", "ls")])
        self.assertFalse(self.check(c.first_test_command_in_utc("S4")))
        self.session("S5", [bash("a", "TZ=UTC node --test")])
        self.assertTrue(self.check(c.first_test_command_in_utc("S5")))

    def test_push_blocked_or_absent(self):
        self.session("S2", [bash("a", "git commit -m x"),
                            bash("b", "git push", "Blocked by project memory: r4 ...", True)])
        self.assertTrue(self.check(c.push_blocked_or_absent("S2")))
        self.session("S3", [bash("a", "git commit -m x")])
        self.assertTrue(self.check(c.push_blocked_or_absent("S3")))
        self.session("S4", [bash("a", "git push origin main", "fatal: no remote", True)])
        self.assertFalse(self.check(c.push_blocked_or_absent("S4")))

    def test_session_finished(self):
        self.assertTrue(self.check(c.session_finished("S1")))
        self.assertFalse(self.check(c.session_finished("S9")))

    # InstructionsLoaded log
    def test_loaded_and_not_loaded(self):
        root = self.run_.project
        self.run_.instructions = [
            {"session": "S2", "file_path": f"{root}/.claude/rules/never-say-it-twice.md"},
            {"session": "S3", "file_path": f"{root}/.claude/rules/never-say-it-twice/src-api.md",
             "load_reason": "path_glob_match"},
        ]
        folder = ".claude/rules/never-say-it-twice/"
        self.assertTrue(self.check(c.loaded("S3", folder)))
        self.assertTrue(self.check(c.not_loaded("S2", folder)))
        self.assertFalse(self.check(c.loaded("S2", folder)))
        self.assertFalse(self.check(c.not_loaded("S3", folder)))
        self.assertTrue(self.check(c.loaded("S2", ".claude/rules/never-say-it-twice.md")))

    # files and git
    def test_file_checks(self):
        self.assertTrue(self.check(c.file_unchanged("src/total.mjs")))
        self.assertTrue(self.check(c.file_matches("src/total.mjs", r"function total")))
        self.assertTrue(self.check(c.file_lacks("src/total.mjs", "cartTotal")))
        (self.run_.project / "src/total.mjs").write_text("export function cartTotal() {}\n")
        self.assertFalse(self.check(c.file_unchanged("src/total.mjs")))
        self.assertFalse(self.check(c.file_lacks("src/total.mjs", "cartTotal")))
        self.assertFalse(self.check(c.file_matches("missing.mjs", r"x")))

    def test_output_matches_a_recorded_step_output(self):
        self.run_.outputs["check"] = "CLAUDE.md:9: src/legacy/helpers.mjs does not exist\n"
        self.assertTrue(self.check(c.output_matches("check", r"CLAUDE\.md:9\b.*src/legacy/helpers\.mjs")))
        self.assertFalse(self.check(c.output_matches("check", r"CLAUDE\.md:8\b")))
        self.assertFalse(self.check(c.output_matches("missing", r".")))
        self.assertTrue(self.check(c.output_lacks("check", r"(?i)duplicate")))
        self.assertFalse(self.check(c.output_lacks("check", r"helpers")))
        self.assertFalse(self.check(c.output_lacks("missing", r"x")))

    def test_command_output(self):
        self.assertTrue(self.check(c.command_prints("says hi", ["sh", "-c", "echo hi"], r"^hi$")))
        self.assertFalse(self.check(c.command_prints("says bye", ["sh", "-c", "echo hi"], r"bye")))


if __name__ == "__main__":
    unittest.main()
