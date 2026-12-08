from __future__ import annotations

import json
import os
import re
import time

from tests.support import ProjectTest


class SessionStartTest(ProjectTest):
    def start(self):
        r = self.hook("session-start", {"hook_event_name": "SessionStart", "source": "startup"})
        self.assertEqual(r.code, 0, r)
        return r

    def protocol(self) -> str:
        out = self.start().json()["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "SessionStart")
        return out["additionalContext"]

    def test_protocol_is_at_most_1800_characters(self):
        self.assertLessEqual(len(self.protocol()), 1800)

    def test_protocol_is_one_text_from_one_place(self):
        text = self.protocol()
        self.assertEqual(text.count("--paths"), 1)
        self.assertNotIn("\n\n\n", text)

    def test_every_option_and_subcommand_the_protocol_names_is_in_nsit_help(self):
        text = self.protocol()
        help_text = self.nsit("help").out
        options = set(re.findall(r"(?<![\w-])--[a-z][a-z-]*", text))
        subcommands = set(re.findall(r"(?<![\w-])nsit ([a-z]+)", text))
        self.assertGreaterEqual(len(options), 12)
        self.assertGreaterEqual(subcommands, {"remember", "learn", "retire", "list", "help"})
        for option in sorted(options):
            with self.subTest(option=option):
                self.assertRegex(help_text, rf"(?<![\w-]){re.escape(option)}(?![\w-])")
        for name in sorted(subcommands):
            with self.subTest(subcommand=name):
                self.assertRegex(help_text, rf"(?m)^nsit {name}\b")

    def test_protocol_covers_where_when_how_scope_ends_enforcement_cleaning_and_lessons(self):
        text = self.protocol()
        for needle in (".claude/rules/never-say-it-twice.md", ".claude/rules/never-say-it-twice/",
                       "load in their folders", "at once", "single quotes",
                       "--why '<their reason, or: reason not given>'",
                       "--paths '", "--when-command '", "--when-prompt '",
                       "'merged:<branch>'", "'tag:<glob>'", "'version:>=x.y.z'", "'date:YYYY-MM-DD'",
                       "'exists:<path>'", "'gone:<path>'", "'commit:<text>'",
                       "--block-command", "--block-paths", '"never" rules', "--detect-command",
                       "--replaces <id>", "--replaces-line <file>:<line>", "--force-new",
                       "nsit learn '<what works>' --why '<what failed>'", "nsit retire <id> --why",
                       "nsit list"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_protocol_names_everything_needed(self):
        text = self.protocol()
        for needle in (".claude/rules/never-say-it-twice.md", "decision", "preference",
                       "convention", "name", "correction", "in passing",
                       "nsit remember '", "--why '", "reason not given",
                       "nsit learn", "nsit retire", "nsit help"):
            self.assertIn(needle, text)

    def test_protocol_says_nsit_runs_as_its_own_command(self):
        text = self.protocol()
        for needle in ("its own command", "`;`", "`&&`", "pipe", "permission prompt"):
            self.assertIn(needle, text)

    def test_protocol_states_facts_rather_than_orders(self):
        text = self.protocol().lower()
        for order in ("you must", "always ", "never ", "do not", "don't", "make sure"):
            self.assertNotIn(order, text)

    def test_renders_rule_file_only_when_there_are_rules(self):
        self.start()
        self.assertFalse(self.rule_file.exists())
        self.nsit("remember", "Use pnpm", "--why", "lockfile")
        self.rule_file.unlink()
        self.start()
        self.assertIn("[r1]", self.rule_file.read_text())
        data = self.ledger()
        data["rules"][0]["status"] = "ended"
        self.ledger_path.write_text(json.dumps(data))
        self.start()
        self.assertFalse(self.rule_file.exists())

    def test_rule_file_is_written_only_when_content_changed(self):
        self.nsit("remember", "Use pnpm", "--why", "lockfile")
        old = time.time() - 3600
        os.utime(self.rule_file, (old, old))
        self.start()
        self.assertEqual(int(self.rule_file.stat().st_mtime), int(old))

    def test_removes_session_files_older_than_seven_days(self):
        sessions = self.state_dir / "sessions"
        sessions.mkdir(parents=True)
        stale, fresh = sessions / "old.json", sessions / "new.json"
        for f in (stale, fresh):
            f.write_text("{}")
        eight_days = time.time() - 8 * 86400
        os.utime(stale, (eight_days, eight_days))
        self.start()
        self.assertFalse(stale.exists())
        self.assertTrue(fresh.exists())

    def test_creates_the_ignored_state_folder(self):
        self.start()
        self.assertEqual((self.state_dir / ".gitignore").read_text(), "*\n")

    def test_corrupt_ledger_is_logged_and_the_protocol_still_arrives(self):
        self.ledger_path.parent.mkdir(parents=True)
        self.ledger_path.write_text("{broken")
        r = self.hook("session-start", {"source": "startup"})
        self.assertEqual(r.code, 0)
        self.assertIn("nsit remember", r.json()["hookSpecificOutput"]["additionalContext"])
        self.assertIn("hook session-start feature protocol", (self.state_dir / "errors.log").read_text())


class HomeFolderProjectTest(ProjectTest):
    """Started in the home folder, rules would land in `~/.claude/rules/` and load in every project."""

    NOTICE = ("never-say-it-twice: not writing rules into your home folder; start Claude Code in a "
              "project folder")

    def test_nothing_is_rendered_into_the_home_rules_folder_and_session_start_says_so(self):
        home = {"HOME": str(self.root)}
        r = self.hook("session-start", {"hook_event_name": "SessionStart", "source": "startup"}, env=home)
        context = r.json()["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(context.count(self.NOTICE), 1)
        r = self.nsit("remember", "Use pnpm", "--why", "npm broke the lockfile", env=home)
        self.assertEqual(r.code, 0, r)
        self.assertIn("Kept r1 in .claude/never-say-it-twice/memory.json", r.out)
        r = self.nsit("remember", "Keep handlers thin", "--why", "x", "--paths", "src/api/**", env=home)
        self.assertEqual(r.code, 0, r)
        self.assertFalse((self.root / ".claude" / "rules").exists())
        self.assertEqual(len(self.ledger()["rules"]), 2)

    def test_an_ordinary_project_gets_no_notice(self):
        r = self.hook("session-start", {"hook_event_name": "SessionStart", "source": "startup"},
                      env={"HOME": str(self.tmp)})
        self.assertNotIn(self.NOTICE, r.out)
