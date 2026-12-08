from __future__ import annotations

from tests.support import ProjectTest


class WritesStayInsideTheProjectTest(ProjectTest):
    def test_symlinked_rules_folder_pointing_outside_is_not_written(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        (self.root / ".claude").mkdir()
        (self.root / ".claude" / "rules").symlink_to(outside)
        r = self.nsit("remember", "Use pnpm", "--why", "lockfile")
        self.assertEqual(r.code, 1, r)
        self.assertIn("outside the project", r.err)
        self.assertNotIn("Traceback", r.err)
        self.assertEqual(list(outside.iterdir()), [])

    def test_symlinked_state_folder_pointing_outside_is_not_written_by_hooks(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        (self.root / ".claude" / "never-say-it-twice").mkdir(parents=True)
        self.state_dir.symlink_to(outside)
        r = self.hook("stop", "{not json")
        self.assertEqual((r.code, r.out), (0, ""))
        self.assertEqual(list(outside.iterdir()), [])
