from __future__ import annotations

import json
import re

from tests.support import ProjectTest


class ListShowHelpTest(ProjectTest):
    def test_list_without_rules(self):
        r = self.nsit("list")
        self.assertEqual(r.code, 0)
        self.assertIn("No rules", r.out)
        self.assertFalse(self.ledger_path.exists())

    def test_list_shows_active_rules_and_all_shows_ended_ones(self):
        self.nsit("remember", "Use pnpm", "--why", "lockfile")
        self.nsit("remember", "Use tabs", "--why", "style")
        data = self.ledger()
        data["rules"][1]["status"] = "ended"
        self.ledger_path.write_text(json.dumps(data))
        r = self.nsit("list")
        self.assertEqual(r.code, 0)
        self.assertIn("- Use pnpm. Why: lockfile.", r.out)
        self.assertNotIn("Use tabs", r.out)
        r = self.nsit("list", "--all")
        self.assertIn("Use pnpm", r.out)
        self.assertRegex(r.out, r"ended.*Use tabs|Use tabs.*ended")

    def test_show_prints_the_full_record(self):
        self.nsit("remember", "Use pnpm", "--why", "lockfile", "--quote", "pnpm please")
        r = self.nsit("show", "r1")
        self.assertEqual(r.code, 0)
        shown = json.loads(r.out)
        self.assertEqual(shown, self.ledger()["rules"][0])

    def test_show_unknown_id_is_a_usage_error(self):
        r = self.nsit("show", "r9")
        self.assertEqual(r.code, 2)
        self.assertIn("r9", r.err)

    def test_help_lists_every_subcommand_and_option_one_line_each(self):
        r = self.nsit("help")
        self.assertEqual(r.code, 0)
        lines = r.out.splitlines()
        for name in ("remember", "list", "show", "help"):
            self.assertTrue(any(re.match(rf"\s*nsit {name}\b", l) for l in lines), name)
        for option in ("--why", "--by", "--quote", "--all"):
            matching = [l for l in lines if re.match(rf"\s+{option}\b", l)]
            self.assertTrue(matching, option)
            self.assertTrue(all(len(l.split(option, 1)[1].strip()) > 0 for l in matching), option)
        self.assertNotIn("nsit hook", r.out)

    def test_no_subcommand_or_unknown_one_is_a_usage_error(self):
        self.assertEqual(self.nsit().code, 2)
        r = self.nsit("frobnicate")
        self.assertEqual(r.code, 2)
        self.assertIn("nsit help", r.err)
