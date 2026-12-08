from __future__ import annotations

from tests.support import ProjectTest


class MomentAndTaskOptionsTest(ProjectTest):
    def test_when_command_rule_is_kept_in_the_ledger_only(self):
        r = self.nsit("remember", "Run migrations with --dry-run first", "--why", "prod broke once",
                      "--when-command", r"\bmigrate\b")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.ledger()["rules"][0]["scope"]["commands"], [r"\bmigrate\b"])
        self.assertFalse(self.rule_file.exists())
        self.assertFalse((self.root / ".claude" / "rules" / "never-say-it-twice").exists())
        self.assertIn(".claude/never-say-it-twice/memory.json", r.out)

    def test_when_prompt_rule_is_kept_in_the_ledger_only(self):
        r = self.nsit("remember", "Bump the changelog", "--why", "users read it",
                      "--when-prompt", "release, ship it")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.ledger()["rules"][0]["scope"]["prompts"], ["release", "ship it"])
        self.assertFalse(self.rule_file.exists())

    def test_list_shows_every_scope_in_words(self):
        self.nsit("remember", "Use pnpm", "--why", "lockfile")
        self.nsit("remember", "Dry-run migrations", "--why", "prod", "--when-command", r"\bmigrate\b")
        self.nsit("remember", "Bump the changelog", "--why", "users", "--when-prompt", "release,ship it")
        out = self.nsit("list").out
        self.assertIn(r"Applies before commands matching `\bmigrate\b`.", out)
        self.assertIn('Applies to tasks about: "release", "ship it".', out)

    def test_invalid_regex_exits_2_and_stores_nothing(self):
        r = self.nsit("remember", "Rule", "--why", "x", "--when-command", "migrate(")
        self.assertEqual(r.code, 2, r)
        self.assertIn("regular expression", r.err)
        self.assertFalse(self.ledger_path.exists())

    def test_empty_prompt_words_exit_2_and_store_nothing(self):
        r = self.nsit("remember", "Rule", "--why", "x", "--when-prompt", " , ")
        self.assertEqual(r.code, 2, r)
        self.assertFalse(self.ledger_path.exists())


class ProtocolNamesScopeOptionsTest(ProjectTest):
    def test_session_start_context_names_the_scope_options(self):
        r = self.hook("session-start", {"hook_event_name": "SessionStart", "source": "startup"})
        text = r.json()["hookSpecificOutput"]["additionalContext"]
        for needle in ("--paths '", "--when-command '", "--when-prompt '"):
            self.assertIn(needle, text)
