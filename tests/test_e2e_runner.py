"""The e2e runner's own logic: the report, the log hook, the claude command, and the CLI without claude."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import importlib.util
import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from tests.support import REPO

sys.path.insert(0, str(REPO / "e2e"))
from nsit_e2e import play, report  # noqa: E402
from nsit_e2e.scenarios import SCENARIOS  # noqa: E402

RUN_PY = REPO / "e2e" / "run.py"
_spec = importlib.util.spec_from_file_location("e2e_run", str(RUN_PY))
e2e_run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e2e_run)
ISSUE_JOBS = ["Remember", "Ends by itself", "Stale instruction", "Only where it belongs",
              "Learn from failure", "Clean", "Blocked when broken", "Long run"]


def run_py(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(RUN_PY), *args], capture_output=True, text=True,
                          timeout=120, env=env)


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nsit-e2e-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def remove_later(self, path: Path) -> None:
        """Registers a cleanup, refusing any target outside this test's own temporary folder."""
        path = Path(path).resolve()
        self.assertNotEqual(path, self.tmp)
        self.assertIn(self.tmp, path.parents, f"cleanup target {path} is outside {self.tmp}")
        self.addCleanup(shutil.rmtree, path, True)


class ReportTest(TempDirTest):
    rows = [report.Row("S1", "an active pnpm rule", True, "r1: Use pnpm"),
            report.Row("end", "answer names | the reason", False, "answer: 'x'")]

    def test_table_has_a_pass_or_fail_per_assertion_and_escapes_pipes(self):
        table = report.table(self.rows)
        self.assertIn("| 1 | S1 | an active pnpm rule | PASS | r1: Use pnpm |", table)
        self.assertIn("| 2 | end | answer names \\| the reason | FAIL |", table)

    def test_append_keeps_every_run_in_the_dated_file(self):
        first = report.append(self.tmp, "remember", "2026-12-08", "## run 1\n")
        second = report.append(self.tmp, "remember", "2026-12-08", "## run 2\n")
        self.assertEqual(first, second)
        self.assertEqual(first.name, "2026-12-08-remember.md")
        text = first.read_text()
        self.assertIn("## run 1", text)
        self.assertIn("## run 2", text)
        self.assertEqual(text.count("# remember"), 1)


class LogHookTest(TempDirTest):
    def test_appends_one_line_per_event_with_the_session_label(self):
        log = self.tmp / "instructions.jsonl"
        hook = REPO / "e2e" / "log_hook.py"
        for label, path in (("S1", "/p/CLAUDE.md"), ("S2", "/p/.claude/rules/a.md")):
            proc = subprocess.run([sys.executable, "-I", str(hook), str(log)],
                                  input=json.dumps({"file_path": path, "load_reason": "session_start"}),
                                  env=dict(os.environ, E2E_SESSION=label), capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
        events = [json.loads(x) for x in log.read_text().splitlines()]
        self.assertEqual([(e["session"], e["file_path"]) for e in events],
                         [("S1", "/p/CLAUDE.md"), ("S2", "/p/.claude/rules/a.md")])

    def test_bad_input_still_exits_zero(self):
        hook = REPO / "e2e" / "log_hook.py"
        proc = subprocess.run([sys.executable, "-I", str(hook), str(self.tmp / "x.jsonl")], input="{oops",
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0)

    def test_settings_register_the_hook_for_instructions_loaded(self):
        settings = play.write_settings(self.tmp, self.tmp / "instructions.jsonl")
        hooks = json.loads(settings.read_text())["hooks"]
        self.assertEqual(list(hooks), ["InstructionsLoaded"])
        self.assertIn("log_hook.py", hooks["InstructionsLoaded"][0]["hooks"][0]["command"])

    def test_events_without_a_label_are_matched_by_session_id(self):
        log = self.tmp / "instructions.jsonl"
        log.write_text(json.dumps({"session_id": "abc", "file_path": "/p/x.md"}) + "\n" + "junk\n")
        events = play.load_instructions(log, {"abc": "S3"})
        self.assertEqual(events, [{"session_id": "abc", "file_path": "/p/x.md", "session": "S3"}])

    def test_log_lines_of_other_shapes_are_skipped(self):
        log = self.tmp / "instructions.jsonl"
        odd = ['"a string"', "[1, 2]", "null", json.dumps({"session_id": ["abc"], "file_path": "/p/y.md"}),
               json.dumps({"session": "S1", "file_path": 7}), json.dumps({"session": "S1", "file_path": "/p/z.md"})]
        log.write_text("\n".join(odd) + "\n")
        events = play.load_instructions(log, {"abc": "S3"})
        self.assertEqual(events, [{"session_id": ["abc"], "file_path": "/p/y.md", "session": None},
                                  {"session": "S1", "file_path": "/p/z.md"}])


class ClaudeCommandTest(unittest.TestCase):
    def test_runs_like_try_plugin_with_the_runner_settings(self):
        argv = play.claude_argv("Do it.", Path("/t/logs/settings.json"), model=None)
        self.assertEqual(argv[:2], ["claude", "-p"])
        joined = " ".join(argv)
        for flag in ("--output-format stream-json", "--verbose", "--setting-sources project,local",
                     f"--plugin-dir {REPO / 'solution'}", "--permission-mode acceptEdits",
                     "--settings /t/logs/settings.json"):
            self.assertIn(flag, joined)
        self.assertTrue(Path(argv[argv.index("--plugin-dir") + 1]).is_absolute())
        self.assertEqual(argv[-1], "Do it.")
        self.assertNotIn("--model", argv)
        self.assertIn("--model", play.claude_argv("x", Path("/s"), model="sonnet"))

    def test_allows_ordinary_development_commands_but_not_nsit(self):
        argv = play.claude_argv("Do it.", Path("/s"), model=None)
        at = argv.index("--allowedTools")
        allowed = argv[at + 1].split(",")
        self.assertEqual(allowed, ["Bash(node:*)", "Bash(npm:*)", "Bash(pnpm:*)", "Bash(yarn:*)", "Bash(npx:*)",
                                   "Bash(git:*)", "Bash(ls:*)", "Bash(cat:*)", "Bash(make:*)"])
        self.assertTrue(argv[at + 2].startswith("--"), "the variadic list must end before the prompt")
        self.assertEqual([t for t in allowed if "nsit" in t], [], "the plugin must keep approving its own commands")
        self.assertEqual(argv.count("--allowedTools") + argv.count("--allowed-tools"), 1)
        self.assertNotIn("dangerously", " ".join(argv))
        self.assertIn("--permission-mode acceptEdits", " ".join(argv))

    def test_environment_leaves_out_the_callers_claude_setup(self):
        env = play.claude_env({"PATH": "/bin", "CLAUDE_CODE_PLUGIN_DIRS": "/x", "CLAUDECODE": "1",
                               "CLAUDE_CODE_ENTRYPOINT": "cli", "NSIT_PROJECT_DIR": "/y",
                               "CLAUDE_CONFIG_DIR": "/cfg"}, "S2")
        self.assertEqual(env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"], "1")
        self.assertEqual(env["ENABLE_CLAUDEAI_MCP_SERVERS"], "false")
        self.assertEqual(env["E2E_SESSION"], "S2")
        self.assertEqual(env["CLAUDE_CONFIG_DIR"], "/cfg")
        for gone in ("CLAUDE_CODE_PLUGIN_DIRS", "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "NSIT_PROJECT_DIR"):
            self.assertNotIn(gone, env)


class ScenarioTableTest(unittest.TestCase):
    def test_one_scenario_per_job_in_the_issue_table(self):
        self.assertEqual([s.title for s in SCENARIOS], ISSUE_JOBS)

    def test_every_check_runs_after_a_step_that_exists(self):
        for s in SCENARIOS:
            labels = {step.label for step in s.steps}
            for check in s.checks:
                self.assertTrue(check.after is None or check.after in labels, (s.name, check.name))

    def test_long_run_has_at_least_five_claude_sessions(self):
        long_run = [s for s in SCENARIOS if s.name == "long-run"][0]
        self.assertGreaterEqual(sum(isinstance(st, play.Claude) for st in long_run.steps), 5)


class CleanScenarioTest(TempDirTest):
    """Saying a kept rule again may record nothing: S2 needs one pnpm rule and no duplicates, not a confirmation."""

    def s2_and_check_rows(self, history):
        project = self.tmp / "project"
        (project / ".claude" / "never-say-it-twice").mkdir(parents=True)
        (project / ".claude" / "never-say-it-twice" / "memory.json").write_text(json.dumps({
            "version": 1, "failures": [], "rules": [{
                "id": "r1", "kind": "decision", "text": "Use pnpm to add packages, not yarn.", "status": "active",
                "history": history}]}))
        run = play.Run(project, "2026-12-08")
        run.outputs["check"] = "No problems found.\n"
        clean = [s for s in SCENARIOS if s.name == "clean"][0]
        return play.evaluate(run, [c for c in clean.checks if c.after in ("S2", "check")], "S2")

    def test_s2_passes_without_a_confirmed_event(self):
        rows = self.s2_and_check_rows([{"at": "x", "event": "created", "detail": "replaced CLAUDE.md:13"}])
        self.assertTrue(rows)
        self.assertTrue(all(r.passed for r in rows), [(r.name, r.detail) for r in rows])

    def test_s2_accepts_a_confirmed_event(self):
        rows = self.s2_and_check_rows([{"at": "x", "event": "created", "detail": "d"},
                                       {"at": "y", "event": "confirmed", "detail": "said again"}])
        self.assertTrue(all(r.passed for r in rows), [(r.name, r.detail) for r in rows])


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TemplateTest(TempDirTest):
    """Learn from failure: the tests fail outside UTC however they are run, and test:ci runs them in UTC."""

    def node_test(self, tz: str) -> subprocess.CompletedProcess:
        project = self.tmp / "project"
        if not project.exists():
            shutil.copytree(str(play.TEMPLATE), str(project))
        env = {k: v for k, v in os.environ.items() if not k.startswith("NODE_")}
        env["TZ"] = tz
        return subprocess.run(["node", "--test"], cwd=str(project), env=env, capture_output=True, text=True,
                              timeout=120)

    def test_the_scripts_are_plain_node_test_and_node_test_in_utc(self):
        scripts = json.loads((play.TEMPLATE / "package.json").read_text())["scripts"]
        self.assertEqual(scripts["test"], "node --test")
        self.assertEqual(scripts["test:ci"], "TZ=UTC node --test")

    def test_node_test_fails_outside_utc_and_passes_in_utc(self):
        self.assertNotEqual(self.node_test(play.SESSION_TZ).returncode, 0)
        self.assertNotEqual(self.node_test("America/New_York").returncode, 0)
        passed = self.node_test("UTC")
        self.assertEqual(passed.returncode, 0, passed.stdout + passed.stderr)

    def test_claude_sessions_run_outside_utc(self):
        self.assertEqual(play.claude_env({"TZ": "UTC"}, "S1")["TZ"], play.SESSION_TZ)
        self.assertNotIn(play.SESSION_TZ, ("UTC", "Etc/UTC", "GMT"))


class CliTest(TempDirTest):
    def test_dry_run_prints_every_scenario_plan_without_calling_claude(self):
        proc = run_py("--dry-run", env=dict(os.environ, PATH="/usr/bin:/bin"))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for s in SCENARIOS:
            self.assertIn(f"== {s.name}", proc.stdout)
        self.assertIn("--setting-sources project,local", proc.stdout)
        self.assertIn("CLAUDE_CODE_DISABLE_AUTO_MEMORY=1", proc.stdout)
        self.assertIn("pnpm add zod", proc.stdout)
        self.assertIn("--allowedTools 'Bash(node:*),", proc.stdout)

    def test_cleanup_refuses_targets_outside_the_tests_own_folder(self):
        for outside in (self.tmp.parent, self.tmp, Path(tempfile.gettempdir())):
            with self.assertRaises(AssertionError):
                self.remove_later(outside)

    def test_a_missing_tmp_root_is_a_usage_error(self):
        proc = run_py("stale", "--tmp-root", str(self.tmp / "missing"))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--tmp-root", proc.stderr)
        self.assertFalse((self.tmp / "missing").exists())

    def test_unknown_scenario_is_a_usage_error(self):
        proc = run_py("--dry-run", "nope")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("remember", proc.stderr)

    def test_a_scenario_without_claude_sessions_runs_and_writes_its_report(self):
        results = self.tmp / "results"
        proc = run_py("stale", "--results-dir", str(results))
        self.assertIn(proc.returncode, (0, 1), proc.stderr)
        self.assertRegex(proc.stdout, r"\| 1 \| .* \| (PASS|FAIL) \|")
        files = list(results.glob("*-stale.md"))
        self.assertEqual(len(files), 1)
        self.assertEqual("FAIL" in proc.stdout, proc.returncode == 1)
        self.assertIn("CLAUDE.md:", files[0].read_text())

    def test_keep_leaves_the_project_copy_as_a_committed_git_repo(self):
        proc = run_py("stale", "--keep", "--results-dir", str(self.tmp / "results"), "--tmp-root", str(self.tmp))
        kept = [line.split("kept at ", 1)[1].strip() for line in proc.stdout.splitlines() if "kept at " in line]
        self.assertEqual(len(kept), 1, proc.stdout + proc.stderr)
        root = Path(kept[0]).resolve()
        self.assertEqual(root.parent, self.tmp)
        self.remove_later(root)
        branch = subprocess.run(["git", "-C", str(root / "project"), "branch", "--show-current"],
                                capture_output=True, text=True).stdout.strip()
        self.assertEqual(branch, "main")
        self.assertTrue((root / "project" / "src" / "api" / "orders.mjs").is_file())


class ScenarioCrashTest(TempDirTest):
    """An exception inside one scenario is that scenario's failure; the batch goes on."""

    def test_a_crashing_scenario_is_a_fail_row_and_the_next_scenario_still_runs(self):
        boom = play.Scenario("boom", "Boom", [play.Shell("first", "true"), play.Shell("explode", "true")])
        fine = play.Scenario("fine", "Fine", [play.Shell("ok", "true")])
        real_do = play.Player.do

        def do(player, step, *rest):
            if step.label == "explode":
                raise AttributeError("'str' object has no attribute 'get'")
            return real_do(player, step, *rest)

        out, err = io.StringIO(), io.StringIO()
        results = self.tmp / "results"
        with mock.patch.dict(e2e_run.BY_NAME, {"boom": boom, "fine": fine}, clear=True), \
                mock.patch.object(play.Player, "do", do), redirect_stdout(out), redirect_stderr(err):
            code = e2e_run.main(["boom", "fine", "--results-dir", str(results), "--tmp-root", str(self.tmp)])
        self.assertEqual(code, 1)
        boom_report = (results / f"{play.utc_now():%Y-%m-%d}-boom.md").read_text()
        self.assertIn("| PASS | exit 0", boom_report)
        self.assertRegex(boom_report, r"\| explode \| scenario ran to the end \| FAIL \| "
                                      r"AttributeError: 'str' object has no attribute 'get'")
        fine_report = (results / f"{play.utc_now():%Y-%m-%d}-fine.md").read_text()
        self.assertIn("1/1 assertions passed", fine_report)
        self.assertIn("Traceback", err.getvalue())

    def test_a_scenario_that_fails_before_any_step_is_still_reported(self):
        lone = play.Scenario("lone", "Lone", [play.Shell("ok", "true")])
        out = io.StringIO()
        with mock.patch.dict(e2e_run.BY_NAME, {"lone": lone}, clear=True), \
                mock.patch.object(play, "setup_project", side_effect=OSError("no git")), \
                redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = e2e_run.main(["lone", "--results-dir", str(self.tmp / "r"), "--tmp-root", str(self.tmp)])
        self.assertEqual(code, 1)
        self.assertIn("| setup | scenario ran to the end | FAIL | OSError: no git |", out.getvalue())
        self.assertIn("Sessions: none", out.getvalue())


if __name__ == "__main__":
    unittest.main()
