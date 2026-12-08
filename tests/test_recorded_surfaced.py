"""A rule Claude recorded, learned or updated in a session counts as surfaced in that session."""
from __future__ import annotations

from tests.test_integration import IntegrationTest


class RecordedRuleIsSurfacedTest(IntegrationTest):
    """A rule Claude recorded in this session is one it knows: no gate shows it to it again."""

    def test_a_folder_rule_recorded_in_the_session_does_not_gate_its_first_edit(self):
        self.keep("remember", "Validate every API input with pydantic", "--why", "one validation style",
                  "--paths", "src/api/**")
        self.assertEqual(self.edit("src/api/users.py"), {})
        self.assertIn("permissionDecision", self.edit("src/api/users.py", "sess-2"))

    def test_command_and_prompt_rules_recorded_in_the_session_are_not_shown_again(self):
        self.keep("remember", "Back up the database first", "--why", "data loss",
                  "--when-command", r"\bmigrate\b")
        self.keep("remember", "Bump the changelog", "--why", "users read it", "--when-prompt", "release")
        self.assertEqual(self.bash("python manage.py migrate"), {})
        self.assertEqual(self.prompt("Cut the release"), {})

    def test_a_learned_rule_and_an_updated_rule_count_as_surfaced(self):
        self.keep("learn", "Migrations run with uv run manage.py migrate", "--why", "python is 3.8",
                  "--when-command", r"\bmigrate\b")
        self.keep("remember", "Keep handlers thin", "--why", "testing", "--force-new", session=False)
        self.keep("update", "r2", "--paths", "src/api/**")
        self.assertEqual(self.bash("python manage.py migrate"), {})
        self.assertEqual(self.edit("src/api/users.py"), {})

    def test_a_confirmed_duplicate_counts_as_surfaced(self):
        self.keep("remember", "Validate every API input with pydantic", "--why", "one validation style",
                  "--paths", "src/api/**", session=False)
        r = self.keep("remember", "Validate every API input with pydantic", "--why", "said again",
                      "--paths", "src/api/**")
        self.assertIn("Already kept as r1", r.out)
        self.assertEqual(self.edit("src/api/users.py"), {})
