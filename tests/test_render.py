from __future__ import annotations

import json

from tests.support import ProjectTest


class RenderTest(ProjectTest):
    def edit_ledger(self, change):
        data = self.ledger()
        change(data)
        self.ledger_path.write_text(json.dumps(data))

    def test_file_has_header_description_and_rules_section(self):
        self.nsit("remember", "Use pnpm", "--why", "lockfile")
        lines = self.rule_file.read_text().splitlines()
        self.assertTrue(lines[0].startswith("<!--") and lines[0].endswith("-->"))
        self.assertIn(".claude/never-say-it-twice/memory.json", lines[0])
        self.assertIn("nsit", lines[0].replace("never-say-it-twice", ""))
        self.assertIn("## Rules", lines)
        self.assertNotIn("## Learned from failures", lines)
        description = [l for l in lines[1:] if l and not l.startswith(("#", "-"))]
        self.assertEqual(len(description), 1)

    def test_lessons_get_their_own_section_and_only_active_unscoped_rules_render(self):
        for text in ("Use pnpm", "Old rule", "API rule", "Run pnpm test"):
            self.nsit("remember", text, "--why", "x")

        def change(data):
            data["rules"][1]["status"] = "ended"
            data["rules"][2]["scope"]["paths"] = ["src/api/**"]
            data["rules"][3]["kind"] = "lesson"
        self.edit_ledger(change)
        self.nsit("remember", "Use tabs", "--why", "x")
        text = self.rule_file.read_text()
        rules, lessons = text.split("## Learned from failures")
        self.assertIn("[r1]", rules)
        self.assertIn("[r5]", rules)
        self.assertIn("[r4]", lessons)
        self.assertNotIn("[r2]", text)
        self.assertNotIn("[r3]", text)
        self.assertLess(text.index("[r1]"), text.index("[r5]"))


class RenderUnderTheLedgerLockTest(ProjectTest):
    def test_rendering_waits_for_a_writer_holding_the_ledger_lock(self):
        import fcntl
        import subprocess
        import time

        from tests.support import base_env, NSIT

        self.nsit("remember", "Use pnpm", "--why", "lockfile")
        self.rule_file.unlink()
        with open(self.state_dir / "memory.lock", "a") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            proc = subprocess.Popen([str(NSIT), "hook", "session-start"], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    env=base_env(CLAUDE_PROJECT_DIR=str(self.root)))
            proc.stdin.write(b'{"session_id": "s"}')
            proc.stdin.close()
            time.sleep(1.0)
            written_while_locked = self.rule_file.exists()
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        proc.wait(timeout=30)
        proc.stdout.close()
        proc.stderr.close()
        self.assertFalse(written_while_locked)
        self.assertTrue(self.rule_file.exists())
