"""A "never" rule recorded without enforcement gets one line saying how to enforce it; it never blocks."""
from __future__ import annotations

from tests.support import ProjectTest

PREFIX = "To enforce it, run: nsit update r1 --block-command "


class EnforceSuggestionTest(ProjectTest):
    def suggestion(self, text: str, *extra: str, command: str = "remember") -> list:
        r = self.nsit(command, text, "--why", "reason not given", *extra)
        self.assertEqual(r.code, 0, r)
        return [line for line in r.out.splitlines() if line.startswith("To enforce it")]

    def test_a_named_command_gets_a_conservative_regex(self):
        cases = {
            "Never run git push to main": r"'\bgit\s+push\b'",
            "Don't use npm in this repo": r"'\bnpm\b'",
            "Do not run `npm install --force`": r"'\bnpm\s+install\s+--force\b'",
            "Stop using yarn, we moved to pnpm": r"'\byarn\b'",
            "No more `rm -rf dist`": r"'\brm\s+-rf\s+dist\b'",
            "Deploys: never use docker compose up for production": r"'\bdocker\s+compose\b'",
        }
        for text, regex in cases.items():
            with self.subTest(text=text):
                if self.ledger_path.exists():
                    self.ledger_path.unlink()  # each case is rule r1
                self.assertEqual(self.suggestion(text, "--force-new"), [PREFIX + regex])
                self.assertEqual(self.ledger()["rules"][-1].get("enforce", {}).get("mode", "remind"), "remind")
                self.assertFalse(any(self.ledger()["rules"][-1]["enforce"].get(k) for k in
                                     ("block_commands", "block_paths", "detect_commands")))

    def test_the_suggested_regex_works_as_a_block(self):
        line = self.suggestion("Never run git push to main")[0]
        regex = line[len(PREFIX) + 1:-1]
        r = self.nsit("update", "r1", "--block-command", regex)
        self.assertEqual(r.code, 0, r)
        out = self.hook("pre-tool-use", self.bash_event("git push origin main")).json()
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_no_nameable_command_gets_the_line_without_a_suggestion(self):
        self.assertEqual(self.suggestion("Never use tabs for indentation"),
                         [PREFIX + "'<a regex for the command>'"])

    def test_learn_gets_it_too(self):
        self.assertEqual(self.suggestion("Do not run `make release` locally", command="learn"),
                         [PREFIX + r"'\bmake\s+release\b'"])

    def test_no_line_when_enforcement_was_given_or_nothing_is_forbidden(self):
        self.assertEqual(self.suggestion("Never run git push", "--block-command", r"\bgit\s+push\b"), [])
        self.assertEqual(self.suggestion("Never run git push to main", "--detect-command", r"\bgit\s+push\b",
                                         "--force-new"), [])
        self.assertEqual(self.suggestion("Use pnpm for installs", "--force-new"), [])
        self.assertEqual(self.suggestion("We never deploy on Fridays", "--force-new"), [])

    def test_no_line_when_the_rule_is_only_confirmed(self):
        self.suggestion("Never run git push to main")
        r = self.nsit("remember", "Never run git push to main", "--why", "again")
        self.assertIn("Already kept as r1", r.out)
        self.assertNotIn("To enforce it", r.out)
