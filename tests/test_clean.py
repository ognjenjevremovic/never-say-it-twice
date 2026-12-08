"""Keeping the instructions clean: duplicates confirm, related rules and lines must say what they replace."""
from __future__ import annotations

from tests.support import ProjectTest


class CleanTest(ProjectTest):
    def remember(self, text: str, *options: str, why: str = "reason not given", env=None):
        return self.nsit("remember", text, "--why", why, *options, env=env)

    def write(self, rel: str, text: str):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def rendered_ids(self) -> list:
        import re
        text = self.rule_file.read_text() if self.rule_file.exists() else ""
        return re.findall(r"\[(r\d+)\]$", text, re.M)


class DuplicateTest(CleanTest):
    RULE = "Leave the checkout folder alone"

    def keep_first(self, *options: str):
        self.assertEqual(self.remember(self.RULE, *options, why="redesign").code, 0)

    def test_a_duplicate_that_adds_an_end_condition_updates_the_rule_and_says_so(self):
        self.keep_first()
        r = self.remember(self.RULE, "--until", "merged:redesign", why="redesign in progress")
        self.assertEqual(r.code, 0, r)
        self.assertIn("Already kept as r1; confirmed again, and updated with what this call adds: until.", r.out)
        self.assertIn("Ends: until branch `redesign` is merged.", r.out)
        (rule,) = self.ledger()["rules"]
        self.assertEqual((rule["until"]["kind"], rule["until"]["value"]), ("merged", "redesign"))
        self.assertEqual([h["event"] for h in rule["history"]], ["created", "confirmed", "updated"])
        self.assertIn('why: "redesign in progress"', rule["history"][1]["detail"])
        self.assertEqual(rule["history"][2]["detail"], "until was null")
        self.assertIn("Ends: until branch `redesign` is merged.", self.rule_file.read_text())

    def test_a_duplicate_that_adds_a_scope_or_enforcement_updates_the_rule(self):
        self.keep_first()
        r = self.remember(self.RULE, "--paths", "src/checkout/**", "--block-paths", "src/checkout/**")
        self.assertEqual(r.code, 0, r)
        self.assertIn("updated with what this call adds: scope, enforce.", r.out)
        (rule,) = self.ledger()["rules"]
        self.assertEqual(rule["scope"]["paths"], ["src/checkout/**"])
        self.assertEqual(rule["enforce"]["block_paths"], ["src/checkout/**"])
        self.assertEqual(rule["enforce"]["mode"], "block")
        self.assertIn("scope was", rule["history"][-1]["detail"])

    def test_a_duplicate_that_conflicts_is_refused_and_asks_for_nsit_update(self):
        for first, second in ((("--until", "merged:redesign"), ("--until", "date:2027-01-01")),
                              (("--paths", "api/**"), ("--paths", "web/**")),
                              (("--block-command", r"\bgit push\b"), ("--block-command", r"\brm\b"))):
            with self.subTest(second):
                self.keep_first(*first)
                before = self.ledger_path.read_bytes()
                r = self.remember(self.RULE, *second)
                self.assertEqual(r.code, 3, r)
                self.assertIn("Already kept as r1, which says", r.out)
                self.assertIn("nsit update r1", r.out)
                self.assertEqual(self.ledger_path.read_bytes(), before)
                self.assertEqual(self.nsit("retire", "r1", "--why", "next case").code, 0)
                self.ledger_path.unlink()

    def test_a_duplicate_says_when_a_secret_was_redacted(self):
        self.keep_first()
        secret = "pass" + "word=hunter2"
        r = self.remember(self.RULE, "--quote", f"{secret} is the staging one")
        self.assertEqual(r.code, 0, r)
        self.assertIn("confirmed again", r.out)
        self.assertIn("looked like a secret", r.out)
        self.assertNotIn("hunter2", r.out + self.ledger_path.read_text())

    def test_a_duplicate_that_repeats_its_options_is_only_confirmed(self):
        self.keep_first("--until", "merged:redesign")
        r = self.remember(self.RULE, "--until", "merged:redesign")
        self.assertEqual(r.out.strip(), "Already kept as r1; confirmed again.")

    def test_replaces_on_a_duplicate_replaces_it(self):
        self.keep_first("--until", "merged:redesign")
        r = self.remember(self.RULE, "--until", "date:2027-01-01", "--replaces", "r1")
        self.assertEqual(r.code, 0, r)
        old, new = self.ledger()["rules"]
        self.assertEqual((old["status"], new["replaces"]), ("replaced", ["r1"]))
        self.assertEqual((new["until"]["kind"], new["until"]["value"]), ("date", "2027-01-01"))

    def test_the_same_rule_twice_keeps_one_rule_with_a_confirmed_event(self):
        self.assertEqual(self.remember("Use pnpm to install packages", why="lockfile").code, 0)
        r = self.remember("Always use pnpm to install packages.", "--by", "Grace", "--quote", "pnpm, please",
                          env={"NSIT_SESSION_ID": "s2"})
        self.assertEqual(r.code, 0, r)
        self.assertEqual(r.out.strip(), "Already kept as r1; confirmed again.")
        (rule,) = self.ledger()["rules"]
        self.assertEqual(rule["text"], "Use pnpm to install packages")
        confirmed = rule["history"][-1]
        self.assertEqual(confirmed["event"], "confirmed")
        self.assertRegex(confirmed["at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertIn("Grace", confirmed["detail"])
        self.assertIn("pnpm, please", confirmed["detail"])
        self.assertEqual(self.rendered_ids(), ["r1"])


class RelatedRuleTest(CleanTest):
    RELATED = "Refused: the new rule touches what these active rules say:"
    ADVICE = "Run again with --replaces <id> if the new rule changes it, or --force-new if both should stay."

    def setUp(self):
        super().setUp()
        self.assertEqual(self.remember("Use npm", why="the CI image has it").code, 0)
        self.before = (self.ledger_path.read_bytes(), self.rule_file.read_bytes())

    def assert_unchanged(self):
        self.assertEqual((self.ledger_path.read_bytes(), self.rule_file.read_bytes()), self.before)

    def test_a_related_rule_exits_3_names_the_rule_and_stores_nothing(self):
        r = self.remember("Use pnpm, not npm")
        self.assertEqual(r.code, 3, r)
        self.assertIn(self.RELATED, r.out)
        self.assertIn("- Use npm. Why: the CI image has it.", r.out)
        self.assertIn("[r1]", r.out)
        self.assertIn(self.ADVICE, r.out)
        self.assert_unchanged()

    def test_a_reversed_rule_is_related_not_confirmed(self):
        for first, reversal in (("Mock the database in unit tests", "Do not mock the database in unit tests"),
                                ("Always rebase feature branches before merging",
                                 "Never rebase feature branches before merging")):
            with self.subTest(reversal):
                self.assertEqual(self.remember(first, "--force-new").code, 0)
                r = self.remember(reversal)
                self.assertEqual(r.code, 3, r)
                self.assertNotIn("confirmed", r.out)
                self.assertIn("--replaces", r.out)


    def test_replaces_ends_the_old_rule_links_both_and_renders_only_the_new_one(self):
        r = self.remember("Use pnpm, not npm", "--replaces", "r1", why="npm breaks the lockfile")
        self.assertEqual(r.code, 0, r)
        self.assertIn("Kept r2", r.out)
        self.assertIn("r1 is replaced by r2", r.out)
        old, new = self.ledger()["rules"]
        self.assertEqual(old["status"], "replaced")
        self.assertEqual(old["replaced_by"], "r2")
        self.assertEqual(old["history"][-1]["event"], "replaced")
        self.assertEqual(new["replaces"], ["r1"])
        self.assertEqual(new["status"], "active")
        self.assertEqual(self.rendered_ids(), ["r2"])
        self.assertIn("replaces r1", self.rule_file.read_text())

    def test_force_new_keeps_both(self):
        r = self.remember("Use pnpm, not npm", "--force-new")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.rendered_ids(), ["r1", "r2"])
        self.assertEqual([x["status"] for x in self.ledger()["rules"]], ["active", "active"])

    def test_replaces_an_unknown_or_inactive_rule_exits_2_and_stores_nothing(self):
        for rid in ("r9", "x"):
            with self.subTest(rid):
                r = self.remember("Use pnpm, not npm", "--replaces", rid)
                self.assertEqual(r.code, 2, r)
                self.assertIn(rid, r.err)
                self.assert_unchanged()
        self.assertEqual(self.nsit("retire", "r1", "--why", "gone").code, 0)
        before = self.ledger_path.read_bytes()
        r = self.remember("Use pnpm, not npm", "--replaces", "r1")
        self.assertEqual(r.code, 2, r)
        self.assertIn("r1 is ended", r.err)
        self.assertEqual(self.ledger_path.read_bytes(), before)

    def test_replaces_cannot_name_the_rule_being_kept(self):
        r = self.remember("Use pnpm, not npm", "--replaces", "r2")
        self.assertEqual(r.code, 2, r)
        self.assert_unchanged()

    def test_rules_that_share_only_generic_words_are_kept_without_options(self):
        for first, second in (("Use pnpm, not npm", "Use ruff, not flake8"),
                              ("Never commit to main", "Never commit secrets")):
            with self.subTest(second):
                self.assertEqual(self.remember(first, "--force-new").code, 0)
                r = self.remember(second)
                self.assertEqual(r.code, 0, r)

    def test_an_unrelated_rule_is_kept_without_options(self):
        r = self.remember("Write tests next to the code they cover")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.rendered_ids(), ["r1", "r2"])

    def test_update_does_not_take_the_recording_options(self):
        r = self.nsit("update", "r1", "--force-new")
        self.assertEqual(r.code, 2, r)


CLAUDE_MD = """\
# Project

Use yarn for everything.
Keep pull requests small.

```sh
yarn install
```
"""


class RelatedLineTest(CleanTest):
    LINES = "Refused: the new rule touches these lines in the instruction files:"
    ADVICE = ("If the new rule outdates a line, run again with --replaces-line <file>:<line> (the plugin removes "
              "that line and keeps it in the rule's history), or --force-new.")

    def test_a_related_line_exits_3_naming_file_and_line_and_stores_nothing(self):
        self.write("CLAUDE.md", CLAUDE_MD)
        r = self.remember("Use pnpm, not yarn")
        self.assertEqual(r.code, 3, r)
        self.assertIn(self.LINES, r.out)
        self.assertIn("CLAUDE.md:3: Use yarn for everything.", r.out)
        self.assertNotIn("CLAUDE.md:7", r.out, "fenced code is not an instruction line")
        self.assertIn(self.ADVICE, r.out)
        self.assertFalse(self.ledger_path.exists())

    def test_a_line_sharing_only_generic_or_family_words_is_not_listed(self):
        self.write("CLAUDE.md", "# Project\n\n- Do not try the plugin in this repo; use ./try-plugin on another "
                                "project.\n- Yarn is the name of our build cat.\n")
        for rule in ("Use pnpm, not npm", "Use pnpm, not yarn", "Use unittest, not pytest"):
            with self.subTest(rule):
                r = self.remember(rule)
                self.assertEqual(r.code, 0, r)
                self.assertEqual(self.nsit("retire", self.ledger()["rules"][-1]["id"], "--why", "x").code, 0)

    def test_force_new_keeps_the_rule_and_the_line(self):
        self.write("CLAUDE.md", CLAUDE_MD)
        r = self.remember("Use pnpm, not yarn", "--force-new")
        self.assertEqual(r.code, 0, r)
        self.assertEqual((self.root / "CLAUDE.md").read_text(), CLAUDE_MD)

    def test_lines_in_other_human_files_count_and_the_plugin_files_do_not(self):
        self.write("AGENTS.md", "- Run the tests with jest\n")
        self.write("src/CLAUDE.md", "Run tests with mocha here.\n")
        self.write(".claude/rules/testing.md",
                   "---\ndescription: run the tests with jest\npaths: src/**\n---\nSnapshot tests run with jest.\n")
        self.assertEqual(self.remember("Use vitest for tests", "--force-new").code, 0)
        r = self.remember("Run the tests with vitest, not jest")
        self.assertEqual(r.code, 3, r)
        self.assertIn("AGENTS.md:1: - Run the tests with jest", r.out)
        self.assertIn("src/CLAUDE.md:1:", r.out)
        self.assertIn(".claude/rules/testing.md:5:", r.out)
        self.assertIn("[r1]", r.out, "related rules and related lines are listed together")
        self.assertNotIn("never-say-it-twice.md", r.out)
        self.assertNotIn(".claude/rules/testing.md:2", r.out, "frontmatter is not an instruction line")


class ReplacesLineTest(CleanTest):
    def test_the_line_named_is_the_line_removed_with_unusual_line_breaks(self):
        for odd in ("\u2028", "\f", "\x0b", "\x1c", "\u0085"):
            with self.subTest(repr(odd)):
                path = self.write("CLAUDE.md", f"# P\n\nIntro text{odd}more intro.\nKeep pull requests small.\n"
                                               "Use yarn for everything.\nDeploy on Fridays only.\n")
                r = self.remember("Use pnpm, not yarn")
                self.assertEqual(r.code, 3, r)
                self.assertIn("CLAUDE.md:5: Use yarn for everything.", r.out)
                r = self.remember("Use pnpm, not yarn", "--replaces-line", "CLAUDE.md:5")
                self.assertEqual(r.code, 0, r)
                self.assertEqual(path.read_text(), f"# P\n\nIntro text{odd}more intro.\nKeep pull requests small.\n"
                                                   "Deploy on Fridays only.\n")
                self.assertEqual(self.nsit("retire", "r1", "--why", "next case").code, 0)
                self.ledger_path.unlink()

    def test_only_list_items_and_sentence_lines_can_be_replaced(self):
        rules = self.write(".claude/rules/api.md", "---\npaths: api/** jest\n---\n# Jest tests\n\n"
                                                   "| runner | jest |\n```\njest --watch\n```\nUse jest for api tests.\n")
        before = rules.read_bytes()
        for number in (1, 2, 4, 5, 6, 7, 8):
            with self.subTest(number):
                r = self.remember("Run api tests with vitest, not jest", "--replaces-line",
                                  f".claude/rules/api.md:{number}")
                self.assertEqual(r.code, 2, r)
                self.assertIn(f"line {number} is not an instruction line", r.err)
                self.assertEqual(rules.read_bytes(), before)
        r = self.remember("Run api tests with vitest, not jest", "--replaces-line", ".claude/rules/api.md:10")
        self.assertEqual(r.code, 0, r)

    def test_a_line_unrelated_to_the_rule_is_refused_and_nothing_changes(self):
        path = self.write("CLAUDE.md", CLAUDE_MD)
        r = self.remember("Use pnpm, not yarn", "--replaces-line", "CLAUDE.md:4")
        self.assertEqual(r.code, 2, r)
        self.assertIn("CLAUDE.md:4 is not related to the new rule", r.err)
        self.assertIn("Keep pull requests small.", r.err)
        self.assertEqual(path.read_text(), CLAUDE_MD)
        self.assertFalse(self.ledger_path.exists())

    def test_replaces_line_removes_only_that_line_and_keeps_its_text_in_the_history(self):
        text = CLAUDE_MD.replace("Keep pull requests small.", "Keep pull requests small; password=hunter2 is fake.")
        path = self.write("CLAUDE.md", text)
        path.chmod(0o640)
        r = self.remember("Use pnpm, not yarn", "--replaces-line", "CLAUDE.md:3", why="one lockfile")
        self.assertEqual(r.code, 0, r)
        self.assertIn("Kept r1", r.out)
        self.assertIn("Removed CLAUDE.md:3", r.out)
        lines = text.splitlines(keepends=True)
        self.assertEqual(path.read_bytes(), "".join(lines[:2] + lines[3:]).encode(),
                         "the rest of the file is byte-identical, unredacted")
        self.assertEqual(path.stat().st_mode & 0o777, 0o640)
        (rule,) = self.ledger()["rules"]
        event = rule["history"][-1]
        self.assertEqual(event["event"], "replaced-line")
        self.assertEqual(event["detail"], "CLAUDE.md:3: Use yarn for everything.")
        self.assertEqual(rule["source"]["replaced_lines"], [{"file": "CLAUDE.md", "line": 3}])
        self.assertEqual(self.rendered_ids(), ["r1"])
        self.assertIn("replaces a line of CLAUDE.md) [r1]", self.rule_file.read_text())

    def test_a_removed_line_takes_one_blank_line_it_leaves_doubled(self):
        path = self.write("AGENTS.md", "# Agents\n\nUse yarn for everything.\n\nKeep it short.\r\n")
        r = self.remember("Use pnpm, not yarn", "--replaces-line", "AGENTS.md:3")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(path.read_bytes(), b"# Agents\n\nKeep it short.\r\n")

    def test_replaces_line_is_repeatable_and_old_text_is_redacted(self):
        secret = "pass" + "word=hunter2"
        path = self.write("CLAUDE.md", f"Use yarn for everything.\nA\nUse yarn, {secret}, for scripts.\nB\n")
        r = self.remember("Use pnpm, not yarn", "--replaces-line", "CLAUDE.md:1",
                          "--replaces-line", "./CLAUDE.md:3")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(path.read_text(), "A\nB\n")
        rule = self.ledger()["rules"][0]
        details = [h["detail"] for h in rule["history"] if h["event"] == "replaced-line"]
        self.assertEqual(details[0], "CLAUDE.md:1: Use yarn for everything.")
        self.assertIn("[redacted]", details[1])
        self.assertNotIn("hunter2", self.ledger_path.read_text())
        self.assertNotIn("hunter2", r.out)

    def test_an_invalid_replaces_line_exits_2_and_changes_nothing(self):
        claude = self.write("CLAUDE.md", CLAUDE_MD)
        self.write("README.md", "Use yarn for everything.\n")
        outside = self.tmp / "CLAUDE.md"
        outside.write_text("Use yarn for everything.\n")
        (self.root / "docs").mkdir()
        (self.root / "docs" / "CLAUDE.md").symlink_to(outside)
        self.assertEqual(self.remember("Write tests next to the code they cover").code, 0)
        own = ".claude/rules/never-say-it-twice.md"
        before = {p: p.read_bytes() for p in (claude, self.ledger_path, self.rule_file, outside)}
        for spec in ("README.md:1", f"{own}:5", "CLAUDE.md:0", "CLAUDE.md:99", "CLAUDE.md:x", "CLAUDE.md", "CLAUDE.md:\u00b2",
                     "CLAUDE.md:\u0663", "CLAUDE.md:+3", "CLAUDE.md: 3",
                     "../CLAUDE.md:1", f"{outside}:1", "docs/CLAUDE.md:1", "missing.md:1"):
            with self.subTest(spec):
                r = self.remember("Use pnpm, not yarn", "--replaces-line", "CLAUDE.md:3", "--replaces-line", spec)
                self.assertEqual(r.code, 2, r)
                self.assertIn("--replaces-line", r.err)
                self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_a_linked_instruction_file_is_refused_and_its_target_unchanged(self):
        self.assertEqual(self.remember("Write tests next to the code they cover").code, 0)
        (self.root / "AGENTS.md").symlink_to(self.ledger_path)
        before = self.ledger_path.read_bytes()
        r = self.remember("Use pnpm, not yarn", "--replaces-line", "AGENTS.md:2", "--force-new")
        self.assertEqual(r.code, 2, r)
        self.assertIn("symbolic link", r.err)
        self.assertEqual(self.ledger_path.read_bytes(), before)

    def test_an_absolute_path_inside_the_project_is_accepted(self):
        path = self.write("CLAUDE.md", CLAUDE_MD)
        r = self.remember("Use pnpm, not yarn", "--replaces-line", f"{path}:3")
        self.assertEqual(r.code, 0, r)
        self.assertNotIn("Use yarn for everything.", path.read_text())


class CrossFileDuplicateTest(CleanTest):
    def stale(self) -> list:
        r = self.nsit("check")
        self.assertEqual(r.code, 0, r)
        return [line for line in r.out.splitlines() if "nearly the same thing" in line]

    def test_near_duplicate_lines_across_files_are_reported(self):
        self.write("CLAUDE.md", "# Project\n\nIntro.\n\n## Rules\n\n- Run the linter before every commit to main.\n")
        self.write("AGENTS.md", "# Agents\n\n* Run the linter before each commit to main\n")
        self.assertEqual(self.stale(), [
            "- CLAUDE.md:7: CLAUDE.md:7 and AGENTS.md:3 say nearly the same thing. Keep one."])
        r = self.hook("session-start", {"hook_event_name": "SessionStart", "source": "startup"})
        self.assertIn("CLAUDE.md:7 and AGENTS.md:3 say nearly the same thing",
                      r.json()["hookSpecificOutput"]["additionalContext"])

    def test_lines_that_say_the_opposite_are_not_reported_as_the_same(self):
        self.write("CLAUDE.md", "- Mock the database in unit tests.\n")
        self.write("AGENTS.md", "- Do not mock the database in unit tests.\n")
        self.assertEqual(self.stale(), [])

    def test_a_clean_project_has_no_such_finding(self):
        self.write("CLAUDE.md", "- Run the linter before every commit to main.\n- Use pnpm.\n"
                                "- Run the linter before every commit to main.\n")  # one file: not across
        self.write("AGENTS.md", "- Keep pull requests small and focused.\n- Use pnpm.\n")  # too short to count
        self.write("src/CLAUDE.md", "Deploy only from the release branch on Fridays.\n")
        self.assertEqual(self.stale(), [])

    def test_a_human_line_and_a_kept_rule_are_compared_but_kept_rules_are_not(self):
        self.write("AGENTS.md", "Run the linter before every commit to main.\n")
        self.assertEqual(self.remember("Run the linter before each commit to the main branch", "--force-new").code, 0)
        self.assertEqual(self.remember("Run the linter before every commit on main today", "--paths", "web/**",
                                       "--force-new").code, 0)
        found = self.stale()
        self.assertIn("- AGENTS.md:1: AGENTS.md:1 and .claude/rules/never-say-it-twice.md:9 say nearly the "
                      "same thing. Keep one.", found)
        self.assertEqual(len(found), 2, found)
        self.assertFalse([f for f in found if f.count("never-say-it-twice") > 1], found)


class SizeNoticeTest(CleanTest):
    NOTICE = ("The always-on project memory holds {n} rules; merge related ones (nsit update / nsit retire) "
              "to keep it short.")

    def keep_ledger(self, everywhere: int, scoped: int = 0, ended: int = 0):
        import json
        rules = []
        for n in range(everywhere + scoped + ended):
            paths = ["web/**"] if everywhere <= n < everywhere + scoped else []
            rules.append({"id": f"r{n + 1}", "kind": "decision", "text": f"Rule number {n + 1}", "why": "x",
                          "by": "Ada", "created": "2026-12-01T00:00:00Z", "source": {"type": "chat"},
                          "scope": {"paths": paths, "commands": [], "prompts": []}, "until": None,
                          "status": "ended" if n >= everywhere + scoped else "active", "history": []})
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        self.ledger_path.write_text(json.dumps({"version": 1, "rules": rules, "failures": []}))

    def context(self) -> str:
        r = self.hook("session-start", {"hook_event_name": "SessionStart", "source": "startup"})
        self.assertEqual(r.code, 0, r)
        return r.json()["hookSpecificOutput"]["additionalContext"]

    def test_more_than_30_always_on_rules_ask_for_a_merge(self):
        self.keep_ledger(31, scoped=3, ended=2)
        self.assertIn(self.NOTICE.format(n=31), self.context())

    def test_30_always_on_rules_are_fine(self):
        self.keep_ledger(30, scoped=5, ended=5)
        self.assertNotIn("always-on project memory holds", self.context())


class LearnTest(CleanTest):
    """`nsit learn` records through the same keep step, so it passes the same checks."""

    def learn(self, text: str, *options: str):
        return self.nsit("learn", text, "--why", "npm test failed", *options)

    def test_learn_confirms_a_duplicate_and_refuses_a_related_rule_or_line(self):
        self.write("CLAUDE.md", "Run the tests with npm test.\n")
        r = self.learn("Run the tests with pnpm test, not npm test")
        self.assertEqual(r.code, 3, r)
        self.assertIn("CLAUDE.md:1:", r.out)
        r = self.learn("Run the tests with pnpm test, not npm test", "--replaces-line", "CLAUDE.md:1")
        self.assertEqual(r.code, 0, r)
        self.assertEqual((self.root / "CLAUDE.md").read_text(), "")
        r = self.learn("Run the tests with pnpm test, not npm test.")
        self.assertEqual(r.out.strip(), "Already kept as r1; confirmed again.")
        r = self.learn("Run the tests with yarn test")
        self.assertEqual(r.code, 3, r)
        self.assertIn("--replaces <id>", r.out)
        r = self.learn("Run the tests with yarn test", "--replaces", "r1")
        self.assertEqual(r.code, 0, r)
        self.assertEqual([(x["kind"], x["status"]) for x in self.ledger()["rules"]],
                         [("lesson", "replaced"), ("lesson", "active")])
