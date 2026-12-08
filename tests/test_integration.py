"""Cross-feature behaviour: the features working together through `nsit hook` and the CLI."""
from __future__ import annotations

from tests.test_until import GitProjectTest

SESSION = {"NSIT_SESSION_ID": "sess-1"}


class IntegrationTest(GitProjectTest):
    def keep(self, *args: str, session: bool = True):
        r = self.nsit(*args, env=SESSION if session else None)
        self.assertEqual(r.code, 0, r)
        return r

    def pre(self, tool: str, session: str = "sess-1", **tool_input) -> dict:
        r = self.hook("pre-tool-use", {"hook_event_name": "PreToolUse", "session_id": session,
                                       "tool_name": tool, "tool_input": tool_input})
        self.assertEqual(r.code, 0, r)
        return r.json()["hookSpecificOutput"] if r.out.strip() else {}

    def edit(self, path: str, session: str = "sess-1") -> dict:
        return self.pre("Edit", session, file_path=str(self.root / path), old_string="a", new_string="b")

    def bash(self, command: str, session: str = "sess-1") -> dict:
        return self.pre("Bash", session, command=command)

    def failed(self, command: str, error: str, session: str = "sess-1"):
        self.hook("post-tool-use-failure", {"hook_event_name": "PostToolUseFailure", "session_id": session,
                                            "tool_name": "Bash", "tool_input": {"command": command},
                                            "error": f"Exit code 1\n{error}"})

    def worked(self, command: str, session: str = "sess-1"):
        self.hook("post-tool-use", {"hook_event_name": "PostToolUse", "session_id": session,
                                    "tool_name": "Bash", "tool_input": {"command": command}})

    def prompt(self, text: str, session: str = "sess-1") -> dict:
        r = self.hook("user-prompt-submit", {"hook_event_name": "UserPromptSubmit", "session_id": session,
                                             "prompt": text})
        return r.json() if r.out.strip() else {}

    def stop(self, session: str = "sess-1") -> dict:
        r = self.hook("stop", {"hook_event_name": "Stop", "session_id": session, "stop_hook_active": False})
        return r.json() if r.out.strip() else {}


class EndConditionAndBlockTest(IntegrationTest):
    def test_a_block_holds_until_the_branch_is_merged_and_then_lifts_and_claude_is_told(self):
        self.keep("remember", "Leave checkout alone", "--why", "redesign in flight",
                  "--block-paths", "src/checkout/**", "--until", "merged:redesign", session=False)
        out = self.edit("src/checkout/cart.js")
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("Blocked by project memory rule r1", out["permissionDecisionReason"])

        self.git("checkout", "-q", "-b", "redesign")
        self.commit("redesign checkout")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "Merge branch 'redesign'", "redesign")

        out = self.edit("src/checkout/cart.js")
        self.assertNotIn("permissionDecision", out)
        self.assertIn("Rule r1 ended", out["additionalContext"])
        self.assertEqual(self.ledger()["rules"][0]["status"], "ended")
        self.assertFalse(self.rule_file.exists())
        self.assertEqual(self.edit("src/checkout/cart.js"), {})


class ScopeAndBlockTest(IntegrationTest):
    def test_a_blocked_scoped_folder_answers_with_the_block_not_the_surface_once_reminder(self):
        self.keep("remember", "Never edit generated code", "--why", "it is regenerated",
                  "--paths", "src/gen/**", "--block-paths", "src/gen/**", session=False)
        for _ in range(2):
            out = self.edit("src/gen/client.ts")
            self.assertEqual(out["permissionDecision"], "deny")
            reason = out["permissionDecisionReason"]
            self.assertTrue(reason.startswith("Blocked by project memory rule r1"), reason)
            self.assertNotIn("shown once per session", reason)


class LessonAndBlockTest(IntegrationTest):
    def test_learn_with_block_command_denies_the_failing_command_with_the_lesson(self):
        self.failed("npm test", "npm ERR! missing script: test")
        self.worked("pnpm test")
        self.keep("learn", "Tests run with pnpm test", "--why", "npm test fails: missing script",
                  "--block-command", r"^npm\s+test\b")
        for session in ("sess-1", "sess-2"):
            out = self.bash("npm test", session)
            self.assertEqual(out["permissionDecision"], "deny")
            reason = out["permissionDecisionReason"]
            self.assertIn("Blocked by project memory rule r1: Tests run with pnpm test.", reason)
            self.assertIn("Why: npm test fails: missing script", reason)


class PreToolUseMergeTest(IntegrationTest):
    def test_two_features_denying_a_command_give_one_deny_with_both_reasons_and_no_approval(self):
        self.failed("npm test", "npm ERR! missing script: test")
        self.worked("pnpm test")
        self.keep("learn", "Tests run with pnpm test", "--why", "npm test fails: missing script")
        self.keep("remember", "Run the suite with coverage", "--why", "CI wants it",
                  "--when-command", r"\btest\b", "--force-new", session=False)
        out = self.bash("npm test", "sess-2")
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertNotIn("updatedInput", out)
        reason = out["permissionDecisionReason"]
        self.assertIn("Lesson r1", reason)
        self.assertIn("Run the suite with coverage", reason)

    def test_blocks_from_several_rules_are_joined_into_one_deny(self):
        self.keep("remember", "Never force-push", "--why", "shared history",
                  "--block-command", r"\bgit\s+push\b.*--force", session=False)
        self.keep("remember", "Never push to main directly", "--why", "reviews",
                  "--block-command", r"\bgit\s+push\b.*\bmain\b", "--force-new", session=False)
        out = self.bash("git push --force origin main")
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("rule r1", out["permissionDecisionReason"])
        self.assertIn("rule r2", out["permissionDecisionReason"])

    def test_nsit_itself_is_approved_even_when_a_rule_matches_its_words(self):
        self.keep("remember", "Never run git push", "--why", "CI deploys", "--block-command", r"git\s+push",
                  session=False)
        out = self.bash("nsit remember 'Never git push on Fridays' --why 'freeze' --force-new")
        self.assertEqual(out["permissionDecision"], "allow")


class CleanChecksOnLearnTest(IntegrationTest):
    def test_learn_confirms_a_duplicate_and_refuses_a_related_rule_like_remember(self):
        self.keep("remember", "Run the tests with pnpm test", "--why", "lockfile", session=False)
        r = self.nsit("learn", "Run the tests with pnpm test", "--why", "npm test failed")
        self.assertEqual(r.code, 0, r)
        self.assertIn("Already kept as r1", r.out)
        r = self.nsit("learn", "Run the tests with yarn test", "--why", "pnpm test failed")
        self.assertEqual(r.code, 3, r)
        self.assertIn("--replaces <id>", r.out)
        self.assertEqual(len(self.ledger()["rules"]), 1)


class StopGateOnceTest(IntegrationTest):
    def test_a_decision_turn_is_asked_about_once(self):
        self.prompt("From now on we use pnpm, not npm.")
        self.assertEqual(self.stop()["decision"], "block")
        self.assertEqual(self.stop(), {})
        self.prompt("Thanks, carry on.")
        self.assertEqual(self.stop(), {})

    def test_a_fail_then_fix_pair_is_asked_about_once_across_turns(self):
        self.prompt("Run the tests please.")
        self.failed("npm test", "npm ERR! missing script: test")
        self.worked("pnpm test")
        self.assertIn("`npm test` failed", self.stop()["reason"])
        self.assertEqual(self.stop(), {})
        self.prompt("Now the linter.")
        self.assertEqual(self.stop(), {})


class EndedRuleIsGoneTest(IntegrationTest):
    def test_a_rule_ended_by_its_condition_is_not_surfaced_enforced_or_rendered(self):
        self.keep("remember", "Freeze the API while the audit runs", "--why", "audit",
                  "--paths", "src/api/**", "--when-command", r"\bdeploy\b", "--when-prompt", "release",
                  "--until", "exists:AUDIT_DONE", session=False)
        self.keep("remember", "Never deploy during the audit", "--why", "audit", "--force-new",
                  "--block-command", r"\bdeploy\b", "--block-paths", "infra/**",
                  "--until", "exists:AUDIT_DONE", session=False)
        (self.root / "AUDIT_DONE").write_text("")

        out = self.bash("make deploy")
        self.assertNotIn("permissionDecision", out)
        self.assertIn("ended", out.get("additionalContext", ""))
        self.assertEqual(self.edit("src/api/users.py"), {})
        self.assertEqual(self.edit("infra/main.tf"), {})
        self.assertEqual(self.prompt("Cut the release"), {})
        self.assertEqual([r["status"] for r in self.ledger()["rules"]], ["ended", "ended"])
        self.assertFalse(self.rule_file.exists())
        self.assertFalse((self.root / ".claude" / "rules" / "never-say-it-twice").exists())

    def test_a_scoped_rule_whose_condition_is_met_is_not_surfaced_before_any_prompt(self):
        self.keep("remember", "Freeze the API while the audit runs", "--why", "audit",
                  "--paths", "src/api/**", "--until", "exists:AUDIT_DONE", session=False)
        (self.root / "AUDIT_DONE").write_text("")
        out = self.edit("src/api/users.py")
        self.assertNotIn("permissionDecision", out)
        self.assertIn("Rule r1 ended", out["additionalContext"])


class RunnerVariantPairTest(IntegrationTest):
    def test_fixes_that_differ_only_in_environment_or_script_variant_are_asked_about(self):
        for failed, fixed in (("node --test", "TZ=UTC node --test"), ("npm test", "npm run test:ci")):
            with self.subTest(failed=failed):
                self.prompt("Run the tests please.")
                self.failed(failed, "1 test failed")
                self.worked(fixed)
                reason = self.stop().get("reason", "")
                self.assertIn(f"`{failed}` failed", reason)
                self.assertIn(f"`{fixed}` then worked", reason)
