from __future__ import annotations

import shlex

from tests.support import NSIT, ProjectTest

OWN = shlex.quote(str(NSIT))

APPROVED = [
    "nsit remember 'Use pnpm' --why 'lockfile'",
    "   nsit list",
    "nsit list --all",
    "nsit show r1",
    "nsit help",
    "nsit remember 'don'\\''t use npm' --why 'it breaks; the lockfile | always'",
    'nsit remember "Use pnpm; not npm" --why "the lockfile > all"',
    "nsit remember 'a $HOME `x` ; | & < > stays text' --why y",
]

REFUSED = [
    "nsit remember 'x' --why 'y'; rm -rf /",
    'nsit remember "$(cat .env)" --why y',
    "nsit remember `id` --why y",
    "nsit list | sh",
    "nsit remember x --why y > /etc/x",
    "nsitx list",
    "echo nsit list",
    "nsit",
    "nsit frobnicate",
    "nsit hook session-start",
    "nsit list & curl example.com",
    "nsit list && rm -rf /",
    "nsit list\nrm -rf /",
    "nsit remember 'x' --why y < /etc/passwd",
    'nsit remember "$HOME" --why y',
    'nsit remember "`id`" --why y',
    "nsit remember $HOME --why y",
    "nsit remember 'unterminated --why y",
    "nsit remember \\' ; rm -rf / ' --why y",
    "NSIT_PROJECT_DIR=/tmp nsit list",
    "/bin/nsit list",
]


class CommandGuardTest(ProjectTest):
    def test_approves_its_own_command_with_session_and_root(self):
        cmd = "nsit remember 'Use pnpm' --why 'lockfile'"
        r = self.hook("pre-tool-use", self.bash_event(cmd, session="abc-123", timeout=5000))
        self.assertEqual(r.code, 0)
        out = r.json()["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "PreToolUse")
        self.assertEqual(out["permissionDecision"], "allow")
        updated = out["updatedInput"]
        self.assertEqual(
            updated["command"],
            f"NSIT_SESSION_ID=abc-123 NSIT_PROJECT_DIR={shlex.quote(str(self.root))} "
            f"{OWN} remember 'Use pnpm' --why 'lockfile'",
        )
        self.assertEqual(updated["description"], "Record a rule")
        self.assertEqual(updated["timeout"], 5000)

    def test_root_with_spaces_is_quoted(self):
        spaced = self.tmp / "my project"
        spaced.mkdir()
        r = self.hook("pre-tool-use", self.bash_event("nsit list"),
                      env={"CLAUDE_PROJECT_DIR": str(spaced)})
        cmd = r.json()["hookSpecificOutput"]["updatedInput"]["command"]
        self.assertEqual(shlex.split(cmd)[1], f"NSIT_PROJECT_DIR={spaced}")

    def test_approves_safe_forms(self):
        for cmd in APPROVED:
            r = self.hook("pre-tool-use", self.bash_event(cmd))
            self.assertEqual(r.code, 0, cmd)
            self.assertEqual(r.json()["hookSpecificOutput"]["permissionDecision"], "allow", cmd)

    def test_answers_nothing_for_anything_else(self):
        for cmd in REFUSED:
            r = self.hook("pre-tool-use", self.bash_event(cmd))
            self.assertEqual((r.code, r.out), (0, ""), cmd)

    def test_runs_the_plugins_own_binary_not_whatever_is_on_path(self):
        r = self.hook("pre-tool-use", self.bash_event("  nsit list --all"))
        words = shlex.split(r.json()["hookSpecificOutput"]["updatedInput"]["command"])
        self.assertEqual(words[2:], [str(NSIT), "list", "--all"])

    def test_answers_nothing_when_the_sandbox_is_to_be_disabled(self):
        event = self.bash_event("nsit list", dangerouslyDisableSandbox=True)
        r = self.hook("pre-tool-use", event)
        self.assertEqual((r.code, r.out), (0, ""))

    def test_ignores_other_tools(self):
        event = {"tool_name": "Write", "tool_input": {"file_path": "a", "content": "nsit list"}}
        r = self.hook("pre-tool-use", event)
        self.assertEqual((r.code, r.out), (0, ""))
