from __future__ import annotations

import json

from tests.support import ProjectTest

LAST = "If the command already follows it, run it again unchanged."


def decision(result):
    if not result.out.strip():
        return None, None
    out = result.json()["hookSpecificOutput"]
    return out.get("permissionDecision"), out.get("permissionDecisionReason")


class CommandGateTest(ProjectTest):
    def setUp(self):
        super().setUp()
        r = self.nsit("remember", "Run migrations with --dry-run first", "--why", "prod broke once",
                      "--when-command", r"\bmigrate\b")
        self.assertEqual(r.code, 0, r)

    def bash(self, command, session="sess-1"):
        return self.hook("pre-tool-use", self.bash_event(command, session=session))

    def test_first_matching_command_in_a_session_is_denied_once_with_the_rule(self):
        r = self.bash("python manage.py migrate")
        self.assertEqual(r.code, 0, r)
        verdict, reason = decision(r)
        self.assertEqual(verdict, "deny")
        lines = reason.splitlines()
        self.assertEqual(lines[0], "Project memory for this command (shown once per session):")
        self.assertTrue(lines[1].startswith("- Run migrations with --dry-run first. Why: prod broke once."))
        self.assertTrue(lines[1].endswith("[r1]"))
        self.assertEqual(lines[-1], LAST)

        self.assertEqual(decision(self.bash("python manage.py migrate")), (None, None))
        self.assertEqual(decision(self.bash("python manage.py migrate", session="sess-2"))[0], "deny")

    def test_non_matching_and_nsit_commands_pass(self):
        self.assertEqual(decision(self.bash("python manage.py migrations-check")), (None, None))
        verdict, _ = decision(self.bash("nsit list"))
        self.assertEqual(verdict, "allow")
        self.assertEqual(decision(self.bash("nsit retire r1 --why 'migrate is gone'"))[0], "allow")
        self.assertEqual(decision(self.bash("python manage.py migrate"))[0], "deny")

    def test_a_matching_command_chained_after_nsit_is_still_surfaced(self):
        for i, command in enumerate(("nsit list && python manage.py migrate",
                                     "nsit help\npython manage.py migrate",
                                     "nsit list | python manage.py migrate")):
            with self.subTest(command=command):
                verdict, reason = decision(self.bash(command, session=f"chain-{i}"))
                self.assertEqual(verdict, "deny")
                self.assertIn("[r1]", reason)

    def test_ended_rules_are_not_surfaced(self):
        data = self.ledger()
        data["rules"][0]["status"] = "ended"
        self.ledger_path.write_text(json.dumps(data))
        self.assertEqual(decision(self.bash("python manage.py migrate")), (None, None))

    def test_surfaced_ids_live_in_the_session_state(self):
        self.bash("python manage.py migrate")
        state = json.loads((self.state_dir / "sessions" / "sess-1.json").read_text())
        self.assertEqual(state["surfaced"], ["r1"])

    def test_several_matching_rules_come_in_one_deny(self):
        self.nsit("remember", "Back up the database first", "--why", "no undo", "--when-command", "migrate")
        _, reason = decision(self.bash("./manage.py migrate"))
        self.assertIn("[r1]", reason)
        self.assertIn("[r2]", reason)


class FolderGateTest(ProjectTest):
    def setUp(self):
        super().setUp()
        r = self.nsit("remember", "Validate every request body", "--why", "clients send junk",
                      "--paths", "src/api/**")
        self.assertEqual(r.code, 0, r)

    def tool(self, event, tool, session="sess-1", **tool_input):
        return self.hook(event, {"session_id": session, "hook_event_name":
                                 "PreToolUse" if event == "pre-tool-use" else "PostToolUse",
                                 "tool_name": tool, "tool_input": tool_input})

    def test_write_of_a_new_file_in_a_scoped_folder_is_denied_once(self):
        target = str(self.root / "src" / "api" / "users.ts")
        verdict, reason = decision(self.tool("pre-tool-use", "Write", file_path=target, content="x"))
        self.assertEqual(verdict, "deny")
        lines = reason.splitlines()
        self.assertIn("(shown once per session)", lines[0])
        self.assertTrue(lines[1].startswith("- Validate every request body. Why: clients send junk."))
        self.assertEqual(lines[-1], LAST)
        self.assertEqual(decision(self.tool("pre-tool-use", "Write", file_path=target, content="x")),
                         (None, None))

    def test_read_of_a_file_in_the_folder_marks_its_rules_surfaced(self):
        (self.root / "src" / "api").mkdir(parents=True)
        (self.root / "src" / "api" / "a.ts").write_text("x")
        r = self.tool("post-tool-use", "Read", file_path=str(self.root / "src" / "api" / "a.ts"))
        self.assertEqual((r.code, r.out), (0, ""))
        edit = self.tool("pre-tool-use", "Edit", file_path=str(self.root / "src" / "api" / "a.ts"),
                         old_string="x", new_string="y")
        self.assertEqual(decision(edit), (None, None))
        unread = self.tool("pre-tool-use", "Edit", session="sess-2",
                           file_path=str(self.root / "src" / "api" / "a.ts"), old_string="x", new_string="y")
        self.assertEqual(decision(unread)[0], "deny")

    def test_relative_paths_multiedit_and_notebooks_are_gated(self):
        self.assertEqual(decision(self.tool("pre-tool-use", "MultiEdit", file_path="src/api/a.ts",
                                            edits=[]))[0], "deny")
        self.assertEqual(decision(self.tool("pre-tool-use", "NotebookEdit", session="sess-2",
                                            notebook_path=str(self.root / "src/api/n.ipynb"),
                                            new_source="x"))[0], "deny")

    def test_other_folders_and_files_outside_the_project_pass(self):
        self.assertEqual(decision(self.tool("pre-tool-use", "Write", file_path=str(self.root / "src/web/a.ts"),
                                            content="x")), (None, None))
        outside = self.tmp / "src" / "api" / "a.ts"
        self.assertEqual(decision(self.tool("pre-tool-use", "Write", file_path=str(outside), content="x")),
                         (None, None))
        sneaky = str(self.root / "src" / "web" / ".." / ".." / ".." / "src" / "api" / "a.ts")
        self.assertEqual(decision(self.tool("pre-tool-use", "Write", file_path=sneaky, content="x")),
                         (None, None))
        self.assertEqual(decision(self.tool("pre-tool-use", "Write", file_path=str(self.root / "src/api/a.ts"),
                                            content="x"))[0], "deny")


class PromptScopeTest(ProjectTest):
    def setUp(self):
        super().setUp()
        r = self.nsit("remember", "Bump the changelog", "--why", "users read it",
                      "--when-prompt", "release,ship it")
        self.assertEqual(r.code, 0, r)

    def prompt(self, text, session="sess-1"):
        r = self.hook("user-prompt-submit", {"session_id": session, "prompt": text,
                                             "hook_event_name": "UserPromptSubmit"})
        self.assertEqual(r.code, 0, r)
        return r.json()["hookSpecificOutput"].get("additionalContext") if r.out.strip() else None

    def test_matching_prompt_gets_the_rule_once_per_session(self):
        context = self.prompt("Please prepare the Release notes")
        lines = context.splitlines()
        self.assertEqual(lines[0], "Project memory for this kind of task:")
        self.assertTrue(lines[1].startswith("- Bump the changelog. Why: users read it."))
        self.assertIsNone(self.prompt("now do the release"))
        self.assertIsNotNone(self.prompt("Let's   SHIP\tIT today", session="sess-2"))

    def test_other_prompts_never_get_it(self):
        for text in ("fix the releases page", "prerelease checks", "shipit is a tool", "refactor auth"):
            with self.subTest(text=text):
                self.assertIsNone(self.prompt(text))


class BrokenLedgerScopeTest(ProjectTest):
    def test_a_hand_edited_bad_glob_or_regex_does_not_break_the_hook(self):
        self.nsit("remember", "Broken", "--why", "x", "--paths", "src/a/**", "--when-command", "a")
        self.nsit("remember", "Validate bodies", "--why", "junk", "--paths", "src/api/**")
        data = self.ledger()
        data["rules"][0]["scope"] = {"paths": ["src/{api"], "commands": ["migrate("], "prompts": []}
        self.ledger_path.write_text(json.dumps(data))
        write = {"session_id": "sess-1", "hook_event_name": "PreToolUse", "tool_name": "Write",
                 "tool_input": {"file_path": str(self.root / "src/api/a.ts"), "content": "x"}}
        verdict, reason = decision(self.hook("pre-tool-use", write))
        self.assertEqual(verdict, "deny")
        self.assertIn("[r2]", reason)
        self.assertEqual(decision(self.hook("pre-tool-use", self.bash_event("python manage.py migrate"))),
                         (None, None))
        self.assertEqual(decision(self.hook("pre-tool-use", self.bash_event("nsit list")))[0], "allow")


class ParallelSurfaceTest(ProjectTest):
    def test_parallel_hooks_keep_every_surfaced_id(self):
        import subprocess

        from tests.support import NSIT, base_env

        folders = [f"d{i}" for i in range(1, 13)]
        for folder in folders:
            self.assertEqual(self.nsit("remember", f"Rule for {folder}", "--why", "x",
                                       "--paths", f"{folder}/**").code, 0)
        env = base_env(CLAUDE_PROJECT_DIR=str(self.root))
        for run in range(5):
            session = f"par-{run}"
            procs = []
            for folder in folders:
                event = {"session_id": session, "hook_event_name": "PreToolUse", "tool_name": "Write",
                         "tool_input": {"file_path": str(self.root / folder / "a.ts"), "content": "x"}}
                proc = subprocess.Popen([str(NSIT), "hook", "pre-tool-use"], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                                        cwd=str(self.root), text=True)
                procs.append((proc, json.dumps(event)))
            for proc, payload in procs:  # every hook gets its event before any is read: they run at once
                proc.stdin.write(payload)
                proc.stdin.close()
            denies = 0
            for proc, _payload in procs:
                out = proc.stdout.read()
                proc.stderr.read()
                proc.wait(timeout=30)
                proc.stdout.close()
                proc.stderr.close()
                denies += '"deny"' in out
            state = json.loads((self.state_dir / "sessions" / f"{session}.json").read_text())
            self.assertEqual(sorted(state["surfaced"]), sorted(f"r{i}" for i in range(1, 13)))
            self.assertEqual(denies, 12)


class SymlinkFolderGateTest(ProjectTest):
    def write(self, file_path, session, env=None):
        event = {"session_id": session, "hook_event_name": "PreToolUse", "tool_name": "Write",
                 "tool_input": {"file_path": str(file_path), "content": "x"}}
        return decision(self.hook("pre-tool-use", event, env=env))[0]

    def link_api(self):
        (self.root / "lib" / "api").mkdir(parents=True)
        (self.root / "src").mkdir()
        (self.root / "src" / "api").symlink_to(self.root / "lib" / "api", target_is_directory=True)

    def test_a_folder_reached_through_a_symlink_inside_the_project_is_gated_by_its_own_name(self):
        self.link_api()
        self.nsit("remember", "Validate bodies", "--why", "junk", "--paths", "src/api/**")
        self.assertEqual(self.write(self.root / "src" / "api" / "new.ts", "s1"), "deny")

    def test_the_resolved_folder_is_gated_too(self):
        self.link_api()
        self.nsit("remember", "Keep lib pure", "--why", "shared", "--paths", "lib/api/**")
        self.assertEqual(self.write(self.root / "src" / "api" / "new.ts", "s1"), "deny")

    def test_a_link_that_resolves_outside_the_project_is_ignored(self):
        outside = self.tmp / "elsewhere"
        outside.mkdir()
        (self.root / "src").mkdir()
        (self.root / "src" / "ext").symlink_to(outside, target_is_directory=True)
        self.nsit("remember", "Vendor code", "--why", "x", "--paths", "src/ext/**")
        self.assertIsNone(self.write(self.root / "src" / "ext" / "a.ts", "s1"))

    def test_a_project_root_reached_through_a_symlink_still_matches(self):
        alias = self.tmp / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        self.nsit("remember", "Validate bodies", "--why", "junk", "--paths", "src/api/**")
        self.assertEqual(self.write(alias / "src" / "api" / "a.ts", "s1"), "deny")
        self.assertEqual(self.write(self.root / "src" / "api" / "a.ts", "s2",
                                    env={"CLAUDE_PROJECT_DIR": str(alias)}), "deny")
