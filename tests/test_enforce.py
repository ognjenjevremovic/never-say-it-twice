from __future__ import annotations

from datetime import datetime, timezone

from tests.support import ProjectTest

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
