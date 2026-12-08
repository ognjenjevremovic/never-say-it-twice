from __future__ import annotations

import json
import os
import shutil
import subprocess

from tests.support import ProjectTest, base_env


class GitProjectTest(ProjectTest):
    """A project with git helpers and one first commit."""

    def setUp(self):
        super().setUp()
        self.git("config", "user.email", "ada@example.invalid")
        self.git("checkout", "-q", "-b", "main")
        self.commit("first")

    def git(self, *args: str) -> str:
        out = subprocess.run(["git", "-C", str(self.root), *args], check=True,
                             capture_output=True, text=True, env=base_env())
        return out.stdout.strip()

    def commit(self, message: str) -> str:
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "--short", "HEAD")


class UntilOptionTest(GitProjectTest):
    def test_until_is_stored_with_kind_value_text_and_rendered(self):
        r = self.nsit("remember", "Leave checkout alone", "--why", "redesign in flight",
                      "--until", "merged:redesign")
        self.assertEqual(r.code, 0, r)
        until = self.ledger()["rules"][0]["until"]
        self.assertEqual(until["kind"], "merged")
        self.assertEqual(until["value"], "redesign")
        self.assertEqual(until["text"], "until branch `redesign` is merged")
        self.assertEqual(until["baseline"], self.git("rev-parse", "--short=12", "HEAD"))
        self.assertIn("Ends: until branch `redesign` is merged.", self.rule_file.read_text())

    def test_texts_for_every_form(self):
        cases = {
            "tag:v2.*": "until a new tag matching `v2.*` is created",
            "version:>=2.0.0": "until the project version is >= 2.0.0",
            "date:2030-01-31": "until 2030-01-31",
            "exists:src/new": "until `src/new` exists",
            "gone:src/old": "until `src/old` is gone",
            "commit:drop legacy": 'until a commit mentions "drop legacy"',
            "the person says so": "until the person says so",
            "until the demo is over": "until the demo is over",
        }
        for condition, text in cases.items():
            with self.subTest(condition):
                r = self.nsit("remember", "Rule " + condition, "--why", "x", "--until", condition,
                   "--force-new")
                self.assertEqual(r.code, 0, r)
                self.assertEqual(self.ledger()["rules"][-1]["until"]["text"], text)
        kinds = [rule["until"]["kind"] for rule in self.ledger()["rules"]]
        self.assertEqual(kinds, ["tag", "version", "date", "exists", "gone", "commit", "manual", "manual"])

    def test_tag_records_matching_tags_at_creation(self):
        self.git("tag", "v1.0.0")
        self.git("tag", "other")
        self.nsit("remember", "Freeze the API", "--why", "release", "--until", "tag:v*")
        until = self.ledger()["rules"][0]["until"]
        self.assertEqual(len(until["tags"]), 1)
        self.assertRegex(until["tags"][0], r"^[0-9a-f]{16}$")
        self.assertNotIn("v1.0.0", json.dumps(until))

    def test_a_condition_redaction_would_change_is_refused(self):
        secret = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
        r = self.nsit("remember", "Rule", "--why", "x", "--until", "exists:" + secret)
        self.assertEqual(r.code, 2, r)
        self.assertIn("secret", r.err)
        self.assertFalse(self.ledger_path.exists())

    def test_outside_git_the_baseline_is_empty(self):
        outside = self.tmp / "plain"
        outside.mkdir()
        r = self.nsit("remember", "Rule", "--why", "x", "--until", "merged:redesign",
                      env={"NSIT_PROJECT_DIR": str(outside)})
        self.assertEqual(r.code, 0, r)
        ledger = json.loads((outside / ".claude/never-say-it-twice/memory.json").read_text())
        self.assertIsNone(ledger["rules"][0]["until"]["baseline"])


class ConditionChecks(GitProjectTest):
    """Helpers that read condition results back through `nsit check`."""

    def remember(self, condition: str) -> str:
        # A number per rule: rules differing only in punctuation would be one rule, confirmed again.
        self.count = getattr(self, "count", 0) + 1
        r = self.nsit("remember", f"Rule {self.count} for {condition}", "--why", "x", "--until", condition,
                   "--force-new")
        self.assertEqual(r.code, 0, r)
        return self.ledger()["rules"][-1]["id"]

    def result(self, rule_id: str, project=None) -> str:
        env = {"NSIT_PROJECT_DIR": str(project)} if project else None
        r = self.nsit("check", env=env)
        self.assertEqual(r.code, 0, r)
        (line,) = [l for l in r.out.splitlines() if l.startswith(f"{rule_id} ")]
        return line

    def assertMet(self, rule_id: str, evidence: str = "", project=None):
        line = self.result(rule_id, project)
        self.assertIn(": met (", line)
        self.assertIn(evidence, line)

    def assertNotMet(self, rule_id: str, project=None):
        self.assertTrue(self.result(rule_id, project).endswith(": not met"))



class MadeOnTheBranchTest(ConditionChecks):
    """A `merged:` rule made on the branch it names ends when that branch is merged, even by a
    fast-forward with no commit after the rule (REVIEW-10 I3)."""

    def rule_on_branch_with_work(self) -> tuple:
        self.git("checkout", "-q", "-b", "feat/x")
        tip = self.commit("feature work")
        return self.remember("merged:feat/x"), tip

    def test_fast_forward_merge_with_no_commit_after_the_rule(self):
        rid, tip = self.rule_on_branch_with_work()
        self.assertEqual(self.ledger()["rules"][0]["until"]["made_on"], "feat/x")
        self.git("checkout", "-q", "main")
        self.assertNotMet(rid)
        self.git("merge", "-q", "--ff-only", "feat/x")
        self.assertMet(rid, f"branch feat/x ({tip}) is merged into HEAD")

    def test_no_ff_merge(self):
        rid, tip = self.rule_on_branch_with_work()
        self.git("checkout", "-q", "main")
        self.commit("main moves on")
        self.git("merge", "-q", "--no-ff", "-m", "Merge branch 'feat/x'", "feat/x")
        self.assertMet(rid, f"branch feat/x ({tip}) is merged into HEAD")

    def test_fast_forward_then_the_branch_deleted(self):
        rid, tip = self.rule_on_branch_with_work()
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "feat/x")
        self.git("branch", "-d", "feat/x")
        self.assertMet(rid, f"branch feat/x ({tip}) is merged into HEAD")

    def test_a_detached_head_at_the_branch_tip_is_not_a_merge(self):
        rid, _tip = self.rule_on_branch_with_work()
        self.git("checkout", "-q", "--detach", "feat/x")
        self.assertNotMet(rid)
        self.assertEqual(self.ledger()["rules"][0]["status"], "active")

    def test_deleted_without_a_merge_is_not_met(self):
        rid, _tip = self.rule_on_branch_with_work()
        self.git("checkout", "-q", "main")
        self.git("branch", "-D", "feat/x")
        self.assertNotMet(rid)

    def test_a_rule_made_on_main_needs_commits_on_the_branch_after_it(self):
        self.git("branch", "feat/x")
        rid = self.remember("merged:feat/x")
        self.assertEqual(self.ledger()["rules"][0]["until"]["made_on"], "main")
        self.git("merge", "-q", "--ff-only", "feat/x")
        self.assertNotMet(rid)
        self.git("checkout", "-q", "feat/x")
        tip = self.commit("feature work")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "feat/x")
        self.assertMet(rid, f"branch feat/x ({tip}) is merged into HEAD")

    def test_a_branch_with_no_work_of_its_own_is_not_merged_by_leaving_it(self):
        self.git("checkout", "-q", "-b", "feat/x")
        rid = self.remember("merged:feat/x")
        self.git("checkout", "-q", "main")
        self.assertNotMet(rid)


class ConditionTableTest(ConditionChecks):
    """Each condition kind, met and unmet."""

    def test_branch_merged_with_commits(self):
        rid = self.remember("merged:redesign")
        self.git("checkout", "-q", "-b", "redesign")
        tip = self.commit("redesign checkout")
        self.git("checkout", "-q", "main")
        self.assertNotMet(rid)
        self.git("merge", "-q", "--ff-only", "redesign")
        self.assertMet(rid, f"branch redesign ({tip}) is merged into HEAD")

    def test_branch_just_created_at_head_is_not_met(self):
        rid = self.remember("merged:redesign")
        self.git("branch", "redesign")
        self.commit("more work on main")
        self.assertNotMet(rid)

    def test_working_on_the_branch_itself_is_not_met(self):
        self.git("checkout", "-q", "-b", "redesign")
        rid = self.remember("merged:redesign")
        self.commit("redesign step")
        self.assertNotMet(rid)

    def test_branch_deleted_after_merge_is_met_through_the_merge_subject(self):
        rid = self.remember("merged:redesign")
        self.git("checkout", "-q", "-b", "redesign")
        self.commit("redesign checkout")
        self.git("checkout", "-q", "main")
        self.commit("main moves on")
        self.git("merge", "-q", "--no-ff", "-m", "Merge pull request #12 from ada/Redesign", "redesign")
        self.git("branch", "-D", "redesign")
        merge = self.git("rev-parse", "--short", "HEAD")
        self.assertMet(rid, f"merge commit {merge} names branch redesign")

    def test_a_merge_subject_before_the_rule_does_not_count(self):
        self.commit("Merge branch 'redesign'")
        rid = self.remember("merged:redesign")
        self.assertNotMet(rid)

    def test_new_tag_versus_pre_existing_one(self):
        self.git("tag", "v1.0.0")
        rid = self.remember("tag:v*")
        self.assertNotMet(rid)
        self.git("tag", "other-tag")
        self.assertNotMet(rid)
        self.git("tag", "v1.1.0")
        self.assertMet(rid, "tag v1.1.0 was created")

    def test_a_pre_existing_tag_that_looks_like_a_token_is_not_new(self):
        old = "release-9f8e7d6c5b4a39281706f5e4d3c2b1a0ffeeddcc"
        self.git("tag", old)
        rid = self.remember("tag:release-*")
        self.assertNotIn("[redacted]", self.ledger_path.read_text())
        self.assertNotMet(rid)
        self.git("tag", "release-2")
        self.assertMet(rid, "tag release-2 was created")

    def test_a_tag_glob_that_redaction_would_change_is_refused(self):
        r = self.nsit("remember", "R", "--why", "x", "--until", "tag:ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8*")
        self.assertEqual(r.code, 2, r)
        self.assertIn("secret", r.err)

    def test_each_version_operator(self):
        (self.root / "package.json").write_text('{"name": "app", "version": "2.1.0"}')
        cases = [
            (">=2.1.0", True), (">=2.2", False), (">2.0.9", True), (">2.1.0", False),
            ("=2.1.0", True), ("=2.0.0", False), ("<=2.1.0", True), ("<=2.0.0", False),
            ("<3", True), ("<2.1.0", False),
        ]
        ids = {self.remember("version:" + v): (v, met) for v, met in cases}
        out = self.nsit("check").out
        for rid, (version, met) in ids.items():
            with self.subTest(version):
                (line,) = [l for l in out.splitlines() if l.startswith(f"{rid} ")]
                if met:
                    self.assertIn(": met (version 2.1.0 in package.json)", line)
                else:
                    self.assertTrue(line.endswith(": not met"), line)

    def test_version_from_pyproject(self):
        (self.root / "pyproject.toml").write_text(
            '[build-system]\nrequires = ["x"]\n\n[tool.poetry]\nname = "app"\nversion = "1.4.2"\n')
        rid = self.remember("version:>=1.4")
        self.assertMet(rid, "version 1.4.2 in pyproject.toml")
        (self.root / "pyproject.toml").write_text('[project]\nname = "app"\nversion = "0.9.0"\n')
        self.assertNotMet(rid)

    def test_past_and_future_date(self):
        past = self.remember("date:2020-01-01")
        future = self.remember("date:2999-12-31")
        self.assertMet(past, "today is ")
        self.assertNotMet(future)

    def test_exists_and_gone(self):
        exists = self.remember("exists:src/new.py")
        gone = self.remember("gone:src/old.py")
        (self.root / "src").mkdir()
        (self.root / "src" / "old.py").write_text("")
        self.assertNotMet(exists)
        self.assertNotMet(gone)
        (self.root / "src" / "new.py").write_text("")
        (self.root / "src" / "old.py").unlink()
        self.assertMet(exists, "`src/new.py` exists")
        self.assertMet(gone, "`src/old.py` is gone")

    def test_commit_text_before_and_after_the_baseline(self):
        self.commit("Drop the legacy importer")
        rid = self.remember("commit:legacy importer")
        self.assertNotMet(rid)
        sha = self.commit("chore: remove LEGACY IMPORTER for good")
        self.assertMet(rid, f'commit {sha} mentions "legacy importer"')

    def test_manual_is_never_met(self):
        rid = self.remember("the person says so")
        self.assertTrue(self.result(rid).endswith(": manual, end it with nsit retire"))

    def test_no_git_repo(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        env = {"NSIT_PROJECT_DIR": str(plain)}
        for condition in ("merged:redesign", "tag:v*", "commit:anything"):
            self.assertEqual(self.nsit("remember", "R " + condition, "--why", "x",
                                       "--until", condition, env=env).code, 0)
        (plain / "here").write_text("")
        self.assertEqual(self.nsit("remember", "R", "--why", "x", "--until", "exists:here", env=env).code, 0)
        for rid in ("r1", "r2", "r3"):
            self.assertNotMet(rid, project=plain)
        self.assertMet("r4", "`here` exists", project=plain)

    def test_a_hand_edited_condition_never_reaches_git_as_an_option(self):
        rid = self.remember("commit:anything")
        self.commit("anything at all")
        data = self.ledger()
        data["rules"][0]["until"]["baseline"] = "--output=" + str(self.tmp / "pwned")
        self.ledger_path.write_text(json.dumps(data))
        self.assertNotMet(rid)
        self.assertFalse((self.tmp / "pwned").exists())


class EndingTest(GitProjectTest):
    def merge_redesign(self) -> str:
        self.git("checkout", "-q", "-b", "redesign")
        tip = self.commit("redesign checkout")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "redesign")
        return tip

    def test_merged_rule_ends_at_the_next_prompt(self):
        self.nsit("remember", "Leave checkout alone", "--why", "redesign in flight",
                  "--until", "merged:redesign")
        self.nsit("remember", "Use pnpm", "--why", "lockfile")
        r = self.hook("user-prompt-submit", {"prompt": "hello"})
        self.assertNotIn("ended", r.out)
        self.assertIn("Leave checkout alone", self.rule_file.read_text())

        tip = self.merge_redesign()
        r = self.hook("user-prompt-submit", {"prompt": "next"})
        self.assertEqual(r.code, 0, r)
        context = r.json()["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Rule r1 ended: until branch `redesign` is merged "
                      f"(branch redesign ({tip}) is merged into HEAD). It no longer applies.", context)
        rendered = self.rule_file.read_text()
        self.assertNotIn("Leave checkout alone", rendered)
        self.assertIn("Use pnpm", rendered)

        shown = json.loads(self.nsit("show", "r1").out)
        self.assertEqual(shown["status"], "ended")
        self.assertEqual(shown["ended"]["reason"], f"branch redesign ({tip}) is merged into HEAD")
        self.assertRegex(shown["ended"]["at"], r"^\d{4}-\d\d-\d\dT")
        self.assertEqual(shown["history"][-1]["event"], "ended")
        self.assertIn(tip, shown["history"][-1]["detail"])

        again = self.hook("user-prompt-submit", {"prompt": "again"})
        self.assertNotIn("ended", again.out)

    def test_met_rule_ends_at_session_start(self):
        self.nsit("remember", "Old rule", "--why", "x", "--until", "date:2020-01-01")
        r = self.hook("session-start", {"source": "startup"})
        context = r.json()["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Rule r1 ended: until 2020-01-01 (today is ", context)
        self.assertFalse(self.rule_file.exists())
        self.assertEqual(self.ledger()["rules"][0]["status"], "ended")


class ProtocolTest(ProjectTest):
    def test_session_start_names_until_and_update(self):
        context = self.hook("session-start", {"source": "startup"}).json()["hookSpecificOutput"]["additionalContext"]
        for needle in ("End by itself: --until 'merged:<branch>'", "nsit update <id>"):
            self.assertIn(needle, context)


class MergeSubjectTest(ConditionChecks):
    """`merged:<b>` through the merge subject: only a merge of <b> itself into the current line."""

    def merge_with_subject(self, subject: str) -> str:
        self.git("checkout", "-q", "-b", "side")
        self.commit("side work")
        self.git("checkout", "-q", "main")
        self.commit("main work")
        self.git("merge", "-q", "--no-ff", "-m", subject, "side")
        self.git("branch", "-D", "side")
        return self.git("rev-parse", "--short", "HEAD")

    def test_merge_subjects_that_name_the_branch_as_the_source(self):
        for subject in ("Merge branch 'redesign'", "Merge branch 'redesign' into main",
                        "Merge branch 'redesign' into 'main'", "Merge pull request #12 from ada/redesign",
                        "merge pull request #12 from ada/Redesign",
                        "Merge remote-tracking branch 'origin/redesign'",
                        "Merge branch 'redesign' of github.com:acme/app"):
            with self.subTest(subject):
                rid = self.remember("merged:redesign")
                sha = self.merge_with_subject(subject)
                self.assertMet(rid, f"merge commit {sha} names branch redesign")

    def test_merge_subjects_that_do_not_merge_the_branch(self):
        for condition, subject in (
                ("merged:redesign", "Merge branch 'main' into redesign"),
                ("merged:redesign", "Merge branch 'main' into 'redesign'"),
                ("merged:redesign", "Merge branch 'redesign' of github.com:acme/app into redesign"),
                ("merged:redesign", "Merge branch 'redesign-v2'"),
                ("merged:redesign", "Merge branch 'old-redesign'"),
                ("merged:redesign", "Merge branch 'feature/redesign'"),
                ("merged:redesign", "Merge pull request #3 from ada/redesign-v2"),
                ("merged:redesign", "Merge pull request #7 from acme/team/redesign"),
                ("merged:redesign", "Merge remote-tracking branch 'origin/redesign2'"),
                ("merged:redesign", "Merge the redesign notes"),
                ("merged:ui", "Merge branch 'build-fix'"),
                ("merged:ui", "Merge branch 'b-ui-ld'")):
            with self.subTest(subject):
                rid = self.remember(condition)
                self.merge_with_subject(subject)
                self.assertNotMet(rid)

    def test_a_non_merge_commit_with_a_merge_subject_does_not_count(self):
        rid = self.remember("merged:redesign")
        self.commit("Merge branch 'redesign'")
        self.assertNotMet(rid)

    def test_merging_main_into_the_branch_while_on_it_is_not_met(self):
        self.git("checkout", "-q", "-b", "redesign")
        self.commit("step")
        rid = self.remember("merged:redesign")
        self.git("checkout", "-q", "main")
        self.commit("hotfix")
        self.git("checkout", "-q", "redesign")
        self.git("merge", "-q", "--no-edit", "main")
        self.assertNotMet(rid)


class BadPathTest(GitProjectTest):
    def test_a_path_the_system_cannot_check_is_skipped_logged_and_others_still_end(self):
        self.nsit("remember", "A", "--why", "b", "--until", "exists:" + "a" * 300)
        self.nsit("remember", "B", "--why", "b", "--until", "date:2000-01-01")
        r = self.nsit("check")
        self.assertEqual(r.code, 0, r)
        self.assertIn("r1 until `" + "a" * 300 + "` exists: not met", r.out)
        hook = self.hook("user-prompt-submit", {"prompt": "hi"})
        self.assertIn("Rule r2 ended", hook.out)
        self.assertEqual([x["status"] for x in self.ledger()["rules"]], ["active", "ended"])
        log = (self.state_dir / "errors.log").read_text()
        self.assertIn("r1", log)
        self.assertIn("File name too long", log)


class MissingBaselineTest(ConditionChecks):
    """A baseline commit that is gone (history rewritten, shallow clone): measure from the creation time."""

    def forget_baselines(self):
        data = self.ledger()
        for rule in data["rules"]:
            rule["until"]["baseline"] = "deadbeef0000"
        self.ledger_path.write_text(json.dumps(data))

    def test_merged_and_commit_fall_back_to_the_creation_time_and_say_so(self):
        merged = self.remember("merged:redesign")
        commit = self.remember("commit:ship it")
        self.forget_baselines()
        line = self.result(merged)
        self.assertTrue(line.endswith(": not met; baseline commit deadbeef0000 not found, measured from "
                                      + self.ledger()["rules"][0]["created"]), line)
        self.git("checkout", "-q", "-b", "redesign")
        tip = self.commit("redesign work")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "redesign")
        sha = self.commit("Ship it")
        self.assertMet(merged, f"branch redesign ({tip}) is merged into HEAD); baseline commit deadbeef0000 "
                               "not found, measured from ")
        self.assertMet(commit, f'commit {sha} mentions "ship it"); baseline commit deadbeef0000 not found')

    def test_the_merge_subject_path_falls_back_too(self):
        rid = self.remember("merged:redesign")
        self.forget_baselines()
        self.git("checkout", "-q", "-b", "redesign")
        self.commit("redesign work")
        self.git("checkout", "-q", "main")
        self.commit("main work")
        self.git("merge", "-q", "--no-ff", "-m", "Merge branch 'redesign'", "redesign")
        self.git("branch", "-D", "redesign")
        self.assertMet(rid, "names branch redesign")


class GitOncePerCallTest(GitProjectTest):
    def test_one_prompt_asks_git_about_the_work_tree_once_whatever_the_number_of_rules(self):
        for i in range(5):
            self.nsit("remember", f"Rule {i}", "--why", "x", "--until", f"merged:branch{i}")
        self.nsit("remember", "Rule c", "--why", "x", "--until", "commit:ship it")
        bin_dir, log = self.tmp / "bin", self.tmp / "git.log"
        bin_dir.mkdir()
        (bin_dir / "git").write_text(f'#!/bin/sh\necho "$*" >> "{log}"\nexec "{shutil.which("git")}" "$@"\n')
        (bin_dir / "git").chmod(0o755)
        r = self.hook("user-prompt-submit", {"prompt": "hi"},
                      env={"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"})
        self.assertEqual(r.code, 0, r)
        calls = log.read_text().splitlines()
        self.assertEqual(sum("--is-inside-work-tree" in c for c in calls), 1, calls)
        self.assertEqual(sum("symbolic-ref" in c for c in calls), 1, calls)
        self.assertEqual(sum("^{commit}" in c and "refs/" not in c for c in calls), 1, calls)
