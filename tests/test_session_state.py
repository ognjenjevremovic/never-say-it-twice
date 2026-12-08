from __future__ import annotations

import json

from tests.redaction_data import SECRET_PROMPT, SECRET_VALUE
from tests.support import ProjectTest


class SessionStateTest(ProjectTest):
    def session(self, sid: str = "sess-1") -> dict:
        return json.loads((self.state_dir / "sessions" / f"{sid}.json").read_text())

    def prompt(self, text: str, sid: str = "sess-1"):
        return self.hook("user-prompt-submit", {"session_id": sid, "prompt": text,
                                                "hook_event_name": "UserPromptSubmit"})

    def test_prompt_records_turn_and_excerpt(self):
        r = self.prompt("From now on use pnpm. " + "x" * 400)
        self.assertEqual((r.code, r.out), (0, ""))
        state = self.session()
        self.assertEqual(state["turn"], 1)
        self.assertEqual(len(state["prompt"]), 280)
        self.assertTrue(state["prompt"].startswith("From now on use pnpm."))
        self.prompt("second")
        self.assertEqual((self.session()["turn"], self.session()["prompt"]), (2, "second"))

    def test_prompt_excerpt_is_redacted(self):
        self.prompt(SECRET_PROMPT)
        raw = (self.state_dir / "sessions" / "sess-1.json").read_text()
        self.assertNotIn(SECRET_VALUE, raw)
        self.assertIn("[redacted]", raw)

    def approved(self, command: str) -> str:
        r = self.hook("pre-tool-use", self.bash_event(command))
        return r.json()["hookSpecificOutput"]["updatedInput"]["command"]

    def ran(self, command: str):
        return self.hook("post-tool-use", {"tool_name": "Bash", "tool_input": {"command": command},
                                           "tool_response": {"stdout": "Kept r1", "stderr": ""}})

    def test_approval_alone_records_nothing(self):
        self.prompt("use pnpm")
        self.approved("nsit remember 'Use pnpm' --why 'lockfile'")
        self.assertIsNone(self.session().get("recorded_turn"))

    def test_a_successful_recording_marks_the_turn(self):
        self.prompt("use pnpm")
        self.prompt("really, use pnpm")
        r = self.ran(self.approved("nsit remember 'Use pnpm' --why 'lockfile'"))
        self.assertEqual((r.code, r.out), (0, ""))
        self.assertEqual(self.session()["recorded_turn"], 2)

    def test_every_recording_subcommand_counts(self):
        for sub in ("learn 'Use pnpm test' --why 'npm test failed'", "update r1 --why x",
                    "retire r1 --why 'merged'"):
            with self.subTest(sub):
                self.prompt("next")
                self.ran(self.approved(f"nsit {sub}"))
                self.assertEqual(self.session()["recorded_turn"], self.session()["turn"])

    def test_reading_commands_and_lookalikes_record_nothing(self):
        self.prompt("hi")
        for command in (self.approved("nsit list"), self.approved("nsit help"),
                        "nsit remember 'Use pnpm' --why 'lockfile'",
                        "NSIT_SESSION_ID=sess-1 NSIT_PROJECT_DIR=/tmp /tmp/nsit remember 'x' --why y",
                        "echo " + self.approved("nsit remember 'x' --why y")):
            with self.subTest(command):
                self.ran(command)
                self.assertIsNone(self.session().get("recorded_turn"))

    def test_refused_command_records_nothing(self):
        self.prompt("hi")
        self.hook("pre-tool-use", self.bash_event("nsit list | sh"))
        self.assertIsNone(self.session().get("recorded_turn"))

    def test_remember_quotes_the_last_prompt_when_no_quote_is_given(self):
        self.prompt("we use pnpm here, npm breaks the lockfile")
        self.nsit("remember", "Use pnpm", "--why", "lockfile", env={"NSIT_SESSION_ID": "sess-1"})
        quote = self.ledger()["rules"][0]["source"]["quote"]
        self.assertEqual(quote, "we use pnpm here, npm breaks the lockfile")

    def test_session_id_cannot_escape_the_sessions_folder(self):
        self.prompt("hello", sid="../../evil")
        files = [p.name for p in (self.state_dir / "sessions").iterdir()]
        self.assertEqual(len(files), 1)
        self.assertFalse((self.root / ".claude" / "evil.json").exists())


class ConcurrentSessionStateTest(ProjectTest):
    def test_parallel_hooks_lose_no_update(self):
        import subprocess

        from tests.support import NSIT, base_env

        env = base_env(CLAUDE_PROJECT_DIR=str(self.root))
        payload = json.dumps({"session_id": "sess-1", "prompt": "go"}).encode()
        procs = [subprocess.Popen([str(NSIT), "hook", "user-prompt-submit"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
                 for _ in range(12)]
        for p in procs:
            p.communicate(payload, timeout=30)
        state = json.loads((self.state_dir / "sessions" / "sess-1.json").read_text())
        self.assertEqual(state["turn"], 12)

    def test_an_update_waits_for_the_session_state_lock(self):
        import fcntl
        import subprocess
        import time

        from tests.support import NSIT, base_env

        self.state_dir.mkdir(parents=True)
        with open(self.state_dir / "sessions.lock", "a") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            proc = subprocess.Popen([str(NSIT), "hook", "user-prompt-submit"], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    env=base_env(CLAUDE_PROJECT_DIR=str(self.root)))
            proc.stdin.write(json.dumps({"session_id": "sess-1", "prompt": "go"}).encode())
            proc.stdin.close()
            time.sleep(1.0)
            written_while_locked = (self.state_dir / "sessions" / "sess-1.json").exists()
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        proc.wait(timeout=30)
        proc.stdout.close()
        proc.stderr.close()
        self.assertFalse(written_while_locked)
        self.assertEqual(json.loads((self.state_dir / "sessions" / "sess-1.json").read_text())["turn"], 1)
