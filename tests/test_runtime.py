from __future__ import annotations

import json
import os
from pathlib import Path

from tests.support import NSIT, ProjectTest

OFF = "never-say-it-twice is off: it needs python3 3.9 or later."


class MissingPythonTest(ProjectTest):
    env = {"NSIT_PYTHON": "/nonexistent/python3"}

    def test_session_start_warns_once_and_exits_zero(self):
        r = self.hook("session-start", env=self.env)
        self.assertEqual(r.code, 0)
        self.assertEqual(json.loads(r.out), {"systemMessage": OFF})
        self.assertEqual(r.out.count("\n"), 1)

    def test_other_hook_events_answer_nothing(self):
        for event in ("pre-tool-use", "user-prompt-submit", "post-tool-use",
                      "post-tool-use-failure", "stop"):
            r = self.hook(event, env=self.env)
            self.assertEqual((r.code, r.out), (0, ""), event)

    def test_cli_call_fails_with_the_sentence_on_stderr(self):
        r = self.nsit("list", env=self.env)
        self.assertEqual(r.code, 1)
        self.assertEqual(r.out, "")
        self.assertEqual(r.err.strip(), OFF)


# A stand-in interpreter: counts its launches, can reject -I as Python 2 does, and can report an
# older version to the program it runs. Everything else goes to the real interpreter.
FAKE_PYTHON = r"""#!/bin/sh
[ -n "${COUNT_FILE:-}" ] && echo run >> "$COUNT_FILE"
for a in "$@"; do
  if [ "$a" = -I ] && [ -n "${FAKE_NO_ISOLATED:-}" ]; then echo "Unknown option: -I" >&2; exit 2; fi
done
n=$#; prev=""
for a in "$@"; do
  arg=$a
  if [ "$prev" = -c ] && [ -n "${FAKE_VERSION:-}" ]; then
    arg="import sys; sys.version_info = $FAKE_VERSION
$a"
  fi
  set -- "$@" "$arg"; prev=$a
done
shift "$n"
exec "$REAL_PYTHON" "$@"
"""


class FakePythonTest(ProjectTest):
    def fake_env(self, **extra) -> dict:
        import sys
        fake = self.tmp / "python3"
        if not fake.exists():
            fake.write_text(FAKE_PYTHON)
            fake.chmod(0o755)
        env = {"NSIT_PYTHON": str(fake), "REAL_PYTHON": sys.executable}
        env.update(extra)
        return env

    def assert_off(self, env: dict):
        r = self.hook("session-start", env=env)
        self.assertEqual((r.code, json.loads(r.out)), (0, {"systemMessage": OFF}))
        r = self.hook("pre-tool-use", self.bash_event("nsit list"), env=env)
        self.assertEqual((r.code, r.out), (0, ""))
        r = self.nsit("list", env=env)
        self.assertEqual((r.code, r.out, r.err.strip()), (1, "", OFF))

    def test_python_3_8_turns_the_plugin_off(self):
        self.assert_off(self.fake_env(FAKE_VERSION="(3, 8, 18)"))

    def test_python_2_turns_the_plugin_off(self):
        self.assert_off(self.fake_env(FAKE_VERSION="(2, 7, 18)", FAKE_NO_ISOLATED="1"))

    def test_one_interpreter_launch_per_call(self):
        count = self.tmp / "launches"
        env = self.fake_env(COUNT_FILE=str(count))
        self.hook("pre-tool-use", self.bash_event("nsit list"), env=env)
        self.assertEqual(count.read_text().count("run"), 1)
        self.nsit("list", env=env)
        self.assertEqual(count.read_text().count("run"), 2)

    def test_the_current_folder_cannot_shadow_a_module(self):
        (self.root / "json.py").write_text("raise SystemExit('shadowed json imported')\n")
        (self.root / "nsit").mkdir()
        (self.root / "nsit" / "__init__.py").write_text("raise SystemExit('shadowed nsit imported')\n")
        r = self.nsit("list")
        self.assertEqual(r.code, 0, r)
        self.assertNotIn("shadowed", r.err)


class SymlinkTest(ProjectTest):
    """People link the CLI into their own PATH; the wrapper must still find the plugin's library."""

    def link(self, name: str, target) -> Path:
        folder = self.tmp / "elsewhere"
        folder.mkdir(exist_ok=True)
        path = folder / name
        path.symlink_to(target)
        return path

    def assert_works(self):
        r = self.nsit("list")
        self.assertEqual(r.code, 0, r)
        self.assertNotIn("Error", r.err)
        r = self.hook("session-start")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(r.err, "", r)
        return r

    def via(self, binary):
        direct = self.assert_works()
        self.binary = binary
        linked = self.assert_works()
        self.assertEqual(linked.out, direct.out)

    def test_the_direct_call_works(self):
        self.assert_works()

    def test_an_absolute_symlink(self):
        self.via(self.link("nsit", NSIT))

    def test_a_relative_symlink(self):
        folder = self.tmp / "elsewhere"
        folder.mkdir(exist_ok=True)
        self.via(self.link("nsit", os.path.relpath(NSIT, folder)))

    def test_a_symlink_to_a_symlink(self):
        self.link("first", NSIT)
        (self.tmp / "bin").mkdir()
        second = self.tmp / "bin" / "nsit"
        second.symlink_to("../elsewhere/first")
        self.via(second)
