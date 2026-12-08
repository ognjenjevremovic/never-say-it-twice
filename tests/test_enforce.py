from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone

from tests.support import NSIT, ProjectTest, base_env

TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")


class EnforceTest(ProjectTest):
    def pre_bash(self, command: str, session: str = "sess-1") -> dict:
        r = self.hook("pre-tool-use", self.bash_event(command, session=session))
        self.assertEqual(r.code, 0, r)
        return r.json()["hookSpecificOutput"] if r.out.strip() else {}

    def remember(self, *args: str):
        r = self.nsit("remember", *args)
        self.assertEqual(r.code, 0, r)
        return r


class BlockCommandTest(EnforceTest):
    def setUp(self):
        super().setUp()
        self.remember("Use pnpm, never npm", "--why", "npm breaks the lockfile",
                      "--block-command", r"\bnpm\b")

    def test_stores_the_pattern_in_block_mode(self):
        enforce = self.ledger()["rules"][0]["enforce"]
        self.assertEqual(enforce, {"block_commands": [r"\bnpm\b"], "block_paths": [],
                                   "detect_commands": [], "mode": "block", "breaks": 0})

    def test_denies_a_matching_command_with_who_why_when_and_how_to_fix(self):
        out = self.pre_bash("npm install x")
        self.assertEqual(out["permissionDecision"], "deny")
        reason = out["permissionDecisionReason"]
        self.assertTrue(reason.startswith(
            "Blocked by project memory rule r1: Use pnpm, never npm. "
            f"Why: npm breaks the lockfile (Ada Lovelace, {TODAY})."), reason)
        self.assertIn("nsit update r1", reason)
        self.assertIn("nsit retire r1 --why", reason)

    def test_passes_a_command_that_does_not_match(self):
        self.assertEqual(self.pre_bash("pnpm install x"), {})
        self.assertEqual(self.pre_bash("ls -la"), {})

    def test_never_blocks_the_plugins_own_commands(self):
        for command in ("nsit retire r1 --why 'npm is fine now'",
                        "nsit remember 'Allow npm' --why 'npm fixed it'",
                        "nsit list"):
            out = self.pre_bash(command)
            self.assertEqual(out.get("permissionDecision"), "allow", command)

    def test_a_chained_command_is_still_checked(self):
        out = self.pre_bash("nsit list && npm install x")
        self.assertEqual(out["permissionDecision"], "deny")

    def test_more_than_one_pattern(self):
        self.remember("Never force-push", "--why", "it rewrites history",
                      "--block-command", r"git\s+push\s+.*--force", "--block-command", r"git\s+push\s+-f\b")
        self.assertEqual(self.ledger()["rules"][1]["enforce"]["block_commands"],
                         [r"git\s+push\s+.*--force", r"git\s+push\s+-f\b"])
        self.assertIn("rule r2", self.pre_bash("git push -f origin main")["permissionDecisionReason"])
        self.assertEqual(self.pre_bash("git push origin main"), {})


class InvalidInputTest(EnforceTest):
    def test_an_invalid_or_empty_pattern_exits_2_and_stores_nothing(self):
        for args in (("--block-command", "npm("), ("--block-command", "  ")):
            r = self.nsit("remember", "Rule", "--why", "x", *args)
            self.assertEqual(r.code, 2, (args, r))
            self.assertFalse(self.ledger_path.exists(), args)


class DetectCommandTest(EnforceTest):
    def setUp(self):
        super().setUp()
        self.remember("Use pnpm", "--why", "npm breaks the lockfile", "--detect-command", r"\bnpm\b")

    def rule(self) -> dict:
        return self.ledger()["rules"][0]

    def test_starts_in_remind_mode_with_no_breaks(self):
        self.assertEqual(self.rule()["enforce"], {"block_commands": [], "block_paths": [],
                                                  "detect_commands": [r"\bnpm\b"],
                                                  "mode": "remind", "breaks": 0})
        self.assertNotIn("Enforced", self.rule_file.read_text())

    def test_first_break_is_allowed_with_a_reminder_and_counted(self):
        out = self.pre_bash("npm install x")
        self.assertNotIn("permissionDecision", out)
        self.assertEqual(out["additionalContext"],
                         "This command breaks project memory rule r1: Use pnpm. "
                         "Why: npm breaks the lockfile. One more break and it will be blocked.")
        rule = self.rule()
        self.assertEqual((rule["enforce"]["mode"], rule["enforce"]["breaks"]), ("remind", 1))
        broken = [h for h in rule["history"] if h["event"] == "broken"]
        self.assertEqual(len(broken), 1)
        self.assertIn("npm install x", broken[0]["detail"])

    def test_second_break_in_a_new_session_is_denied_and_escalates(self):
        self.pre_bash("npm install x", session="sess-1")
        out = self.pre_bash("npm run build", session="sess-2")
        self.assertEqual(out["permissionDecision"], "deny")
        reason = out["permissionDecisionReason"]
        self.assertTrue(reason.startswith("Blocked by project memory rule r1: Use pnpm."), reason)
        self.assertIn(f"Blocked since {TODAY} after 2 breaks.", reason)
        self.assertIn("nsit retire r1 --why", reason)
        self.assertTrue(reason.endswith("It was broken twice, so it is now blocked."), reason)
        rule = self.rule()
        events = [h["event"] for h in rule["history"]]
        self.assertEqual(events.count("broken"), 2)
        self.assertEqual(events.count("escalated"), 1)
        self.assertEqual((rule["enforce"]["mode"], rule["enforce"]["breaks"]), ("block", 2))
        self.assertIn("Enforced: `npm` commands are blocked.", self.rule_file.read_text())

    def test_after_escalation_every_attempt_is_denied_without_counting(self):
        self.pre_bash("npm install x")
        self.pre_bash("npm install y")
        out = self.pre_bash("npm install z")
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("after 2 breaks", out["permissionDecisionReason"])
        self.assertNotIn("broken twice", out["permissionDecisionReason"])
        self.assertEqual(self.rule()["enforce"]["breaks"], 2)
        self.assertEqual([h["event"] for h in self.rule()["history"]].count("broken"), 2)

    def test_non_matching_and_own_commands_are_not_counted(self):
        self.assertEqual(self.pre_bash("pnpm install x"), {})
        self.assertEqual(self.pre_bash("nsit retire r1 --why 'npm is fine'")["permissionDecision"], "allow")
        self.assertEqual(self.rule()["enforce"]["breaks"], 0)

    def test_a_command_another_rule_blocks_is_not_counted(self):
        self.remember("Never npm publish", "--why", "releases go through CI",
                      "--block-command", r"npm\s+publish")
        out = self.pre_bash("npm publish")
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertNotIn("rule r1", out["permissionDecisionReason"])
        self.assertEqual(self.rule()["enforce"]["breaks"], 0)

    def test_the_counted_command_is_redacted(self):
        self.pre_bash("npm publish --token=ghp_" + "a1B2" * 10)
        detail = [h for h in self.rule()["history"] if h["event"] == "broken"][0]["detail"]
        self.assertNotIn("a1B2a1B2", detail)
        self.assertNotIn("a1B2a1B2", self.ledger_path.read_text())

    def test_concurrent_breaks_remind_once_and_deny_the_rest(self):
        env = base_env(CLAUDE_PROJECT_DIR=str(self.root))
        payload = json.dumps(dict(self.bash_event("npm install x"), cwd=str(self.root)))
        procs = [subprocess.Popen([str(NSIT), "hook", "pre-tool-use"], env=env, text=True,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                 for _ in range(6)]
        outs = [json.loads(p.communicate(payload, timeout=30)[0])["hookSpecificOutput"] for p in procs]
        decisions = sorted(o.get("permissionDecision", "remind") for o in outs)
        self.assertEqual(decisions, ["deny"] * 5 + ["remind"])
        self.assertEqual(self.rule()["enforce"]["breaks"], 2)

    def test_a_secret_cut_by_the_length_cap_is_still_redacted(self):
        token = "ghp" + "_" + "Zx9Qw3Er7Ty1Ui5Op2As8Df4Gh6Jk0Lm"  # built from parts: no secret-shaped literal
        self.pre_bash("npm publish " + "x" * 176 + " " + token)
        detail = [h for h in self.rule()["history"] if h["event"] == "broken"][0]["detail"]
        self.assertNotIn("ghp_", detail)
        self.assertLessEqual(len(detail), 200)

    def test_invalid_pattern_exits_2_and_stores_nothing(self):
        self.ledger_path.unlink()
        for value in ("[npm", " "):
            r = self.nsit("remember", "Rule", "--why", "x", "--detect-command", value)
            self.assertEqual(r.code, 2, r)
            self.assertFalse(self.ledger_path.exists())


class EnforcedLineTest(EnforceTest):
    def test_block_patterns_read_in_words_when_simple(self):
        cases = [
            ((r"\bnpm\b",), "`npm` commands"),
            ((r"^git\s+push\b",), "`git push` commands"),
            ((r"rm\s+-rf",), "`rm -rf` commands"),
            ((r"\bnpm\b", r"\byarn\b"), "`npm` commands and `yarn` commands"),
            ((r"npm (install|i)\b",), r"commands matching `npm (install|i)\b`"),
            ((r"curl.*\| *sh",), r"commands matching `curl.*\| *sh`"),
        ]
        for i, (patterns, words) in enumerate(cases, start=1):
            args = [a for p in patterns for a in ("--block-command", p)]
            out = self.remember(f"Rule {i}", "--why", "x", *args).out
            self.assertIn(f"- Rule {i}. Why: x. Enforced: {words} are blocked. (Ada Lovelace,", out)
            self.assertIn(f"Enforced: {words} are blocked. (", self.rule_file.read_text())


class BlockPathsTest(EnforceTest):
    def setUp(self):
        super().setUp()
        self.remember("Leave checkout alone", "--why", "the redesign rewrites it",
                      "--block-paths", "src/checkout/**, legacy/*.js")

    def pre_edit(self, path: str, tool: str = "Edit", key: str = "file_path", session: str = "sess-1",
                 env: dict | None = None) -> dict:
        event = {"session_id": session, "hook_event_name": "PreToolUse", "tool_name": tool,
                 "tool_input": {key: path, "old_string": "a", "new_string": "b"}}
        r = self.hook("pre-tool-use", event, env=env)
        self.assertEqual(r.code, 0, r)
        return r.json()["hookSpecificOutput"] if r.out.strip() else {}

    def test_stores_the_globs_in_block_mode_and_renders_them(self):
        enforce = self.ledger()["rules"][0]["enforce"]
        self.assertEqual((enforce["block_paths"], enforce["mode"]), (["src/checkout/**", "legacy/*.js"], "block"))
        self.assertIn("Enforced: writes to `src/checkout/**` and writes to `legacy/*.js` are blocked.",
                      self.rule_file.read_text())

    def test_denies_every_file_tool_inside_a_blocked_path(self):
        for tool, key in (("Edit", "file_path"), ("Write", "file_path"),
                          ("MultiEdit", "file_path"), ("NotebookEdit", "notebook_path")):
            out = self.pre_edit(str(self.root / "src/checkout/a.ts"), tool, key)
            self.assertEqual(out.get("permissionDecision"), "deny", tool)
            self.assertTrue(out["permissionDecisionReason"].startswith(
                "Blocked by project memory rule r1: Leave checkout alone. Why: the redesign rewrites it "
                f"(Ada Lovelace, {TODAY})."), tool)
            self.assertIn("nsit retire r1 --why", out["permissionDecisionReason"])

    def test_a_relative_path_is_taken_from_the_project_root(self):
        self.assertEqual(self.pre_edit("legacy/old.js")["permissionDecision"], "deny")

    def test_paths_that_do_not_match_or_lie_outside_the_project_pass(self):
        for path in (self.root / "src/checkout-v2/a.ts", self.root / "legacy/deep/old.js",
                     self.root / "src/app.ts", self.tmp / "src/checkout/a.ts"):
            self.assertEqual(self.pre_edit(str(path)), {}, path)

    def test_either_path_key_is_checked(self):
        event = {"session_id": "s", "tool_name": "NotebookEdit",
                 "tool_input": {"file_path": "README.md", "notebook_path": "src/checkout/n.ipynb"}}
        out = self.hook("pre-tool-use", event).json()["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")

    def test_a_file_name_with_a_newline_is_still_matched(self):
        self.assertEqual(self.pre_edit("src/checkout/a\nb.ts")["permissionDecision"], "deny")

    def test_a_dot_dot_path_is_resolved_first(self):
        path = str(self.root / "src/other/../checkout/a.ts")
        self.assertEqual(self.pre_edit(path)["permissionDecision"], "deny")

    def test_bash_commands_are_not_matched_against_paths(self):
        self.assertEqual(self.pre_bash("cat src/checkout/a.ts"), {})

    def test_invalid_globs_exit_2_and_store_nothing(self):
        self.ledger_path.unlink()
        for value in ("/etc/**", "~/x", "../x/**", "src/../../x", "src/{a,b", "src/{a,../b}/**", "src/a}",
                      "", " , ", "src/a\nb/**", "src/\x1b[0m/**"):
            r = self.nsit("remember", "Rule", "--why", "x", "--block-paths", value)
            self.assertEqual(r.code, 2, (value, r))
            self.assertFalse(self.ledger_path.exists(), value)

    def test_a_symlinked_folder_is_matched_by_its_name_and_by_its_target(self):
        (self.root / "shared/checkout").mkdir(parents=True)
        (self.root / "src").mkdir()
        (self.root / "src/checkout").symlink_to("../shared/checkout")
        self.assertEqual(self.pre_edit(str(self.root / "src/checkout/a.ts"))["permissionDecision"], "deny")
        self.remember("Leave shared alone", "--why", "x", "--block-paths", "shared/**")
        (self.root / "app").symlink_to("shared")
        self.assertIn("rule r2", self.pre_edit("app/checkout/b.ts")["permissionDecisionReason"])

    def test_dot_dot_after_a_symlink_follows_the_symlink_first(self):
        (self.root / "src/checkout/sub").mkdir(parents=True)
        (self.root / "link").symlink_to("src/checkout/sub")
        self.assertEqual(self.pre_edit(str(self.root) + "/link/../a.ts")["permissionDecision"], "deny")

    def test_a_symlink_that_resolves_outside_the_project_is_ignored(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        (self.root / "legacy").symlink_to(outside)
        self.assertEqual(self.pre_edit("legacy/old.js"), {})

    def test_case_variants_are_blocked_only_on_a_case_insensitive_filesystem(self):
        insensitive, sensitive = {"NSIT_CASE_INSENSITIVE": "1"}, {"NSIT_CASE_INSENSITIVE": "0"}
        self.assertEqual(self.pre_edit("SRC/Checkout/new.ts", env=insensitive)["permissionDecision"], "deny")
        self.assertEqual(self.pre_edit("Legacy/OLD.JS", env=insensitive)["permissionDecision"], "deny")
        self.assertEqual(self.pre_edit("SRC/Checkout/new.ts", env=sensitive), {})
        self.assertEqual(self.pre_edit("src/checkout/new.ts", env=sensitive)["permissionDecision"], "deny")

    def test_brace_globs_are_accepted_and_split_only_at_top_level_commas(self):
        r = self.remember("Leave api and web", "--why", "x", "--block-paths", "src/{api,web}/**, *.{ts,tsx}")
        self.assertIn("r2", r.out)
        self.assertEqual(self.ledger()["rules"][1]["enforce"]["block_paths"], ["src/{api,web}/**", "*.{ts,tsx}"])
        self.assertIn("rule r2", self.pre_edit("src/web/a.js")["permissionDecisionReason"])
        self.assertIn("rule r2", self.pre_edit("docs/b.tsx")["permissionDecisionReason"])
        self.assertEqual(self.pre_edit("src/cli/a.js"), {})

    def test_a_broken_glob_in_a_hand_edited_ledger_skips_only_that_glob(self):
        self.remember("Leave legacy", "--why", "x", "--block-paths", "old/**")
        data = self.ledger()
        data["rules"][0]["enforce"]["block_paths"] = ["src/{a", "src/checkout/**"]
        self.ledger_path.write_text(json.dumps(data))
        self.assertIn("rule r1", self.pre_edit("src/checkout/a.ts")["permissionDecisionReason"])
        self.assertIn("rule r2", self.pre_edit("old/x.js")["permissionDecisionReason"])
        log = (self.state_dir / "errors.log").read_text()
        self.assertIn("src/{a", log)
        self.assertIn("r1", log)


class InactiveRuleTest(EnforceTest):
    def test_a_rule_that_is_not_active_never_blocks_or_counts(self):
        self.remember("Never npm", "--why", "x", "--block-command", r"\bnpm\b", "--block-paths", "src/**")
        self.remember("Use pnpm", "--why", "x", "--detect-command", r"\bnpm\b", "--force-new")
        data = self.ledger()
        data["rules"][0]["status"] = "ended"
        data["rules"][1]["status"] = "replaced"
        self.ledger_path.write_text(json.dumps(data))
        self.assertEqual(self.pre_bash("npm install x"), {})
        event = {"session_id": "s", "tool_name": "Write",
                 "tool_input": {"file_path": str(self.root / "src/a.ts"), "content": "x"}}
        self.assertEqual(self.hook("pre-tool-use", event).out.strip(), "")
        self.assertEqual(self.ledger()["rules"][1]["enforce"]["breaks"], 0)


class SecretShapedPatternTest(EnforceTest):
    MESSAGE = "This pattern looks like it holds a secret; write it without the secret."

    def test_a_pattern_redaction_would_change_is_refused_not_rewritten(self):
        for flag, value in (("--block-command", r"token=\S+"), ("--detect-command", r"api_key:\s*\w+"),
                            ("--block-paths", "build/aZ9qW3eR7tY1uI5oP2aS8dF4gH6jK0lM/**")):
            r = self.nsit("remember", "No tokens", "--why", "they leak", flag, value)
            self.assertEqual(r.code, 2, (flag, r))
            self.assertIn(self.MESSAGE, r.err)
            self.assertFalse(self.ledger_path.exists(), flag)

    def test_a_pattern_without_a_secret_is_stored_exactly(self):
        self.remember("No tokens on the command line", "--why", "they leak", "--block-command", r"\btoken=")
        self.assertEqual(self.ledger()["rules"][0]["enforce"]["block_commands"], [r"\btoken="])
        self.assertEqual(self.pre_bash("curl x?token=abc")["permissionDecision"], "deny")


class BlockAndScopeTest(EnforceTest):
    def test_a_blocked_write_into_a_scoped_folder_gets_only_the_block_message(self):
        self.remember("Leave checkout alone", "--why", "the redesign rewrites it",
                      "--paths", "src/checkout/**", "--block-paths", "src/checkout/**")
        for session in ("sess-1", "sess-1", "sess-2"):
            event = {"session_id": session, "tool_name": "Write",
                     "tool_input": {"file_path": str(self.root / "src/checkout/new.ts"), "content": "x"}}
            out = self.hook("pre-tool-use", event).json()["hookSpecificOutput"]
            self.assertEqual(out["permissionDecision"], "deny")
            self.assertTrue(out["permissionDecisionReason"].startswith(
                "Blocked by project memory rule r1: Leave checkout alone."), out["permissionDecisionReason"])
            self.assertNotIn("shown once per session", out["permissionDecisionReason"])
