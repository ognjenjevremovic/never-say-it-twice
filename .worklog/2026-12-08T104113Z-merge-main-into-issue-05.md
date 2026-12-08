# Merge main into ISSUE-05

**Their words:**

> `main` has moved on: it now holds ISSUE-02 (scope: `nsit.globs`, `nsit.patterns`, a `rule_sentence` hook in `registry.py`/`render.py`) and a fix for a test that deleted the system temp folder (the cause of the flaky runs you saw). Merging this branch into `main` conflicts in `solution/lib/nsit/render.py` (your shared `_sentence` helper vs ISSUE-02's `rule_sentence`). Merge `main` into this branch now (merge commit, no rebase), resolve the conflict keeping both behaviours with ONE shared helper, and make `TMPDIR=$(mktemp -d) scripts/test` green on both Pythons, checking the suite's own exit status before committing. Also use `nsit.patterns` for your `--failed` validation if it fits. Final report: conflicts and resolution, tests with results. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for merging main into ISSUE-05`.

**What I did:**

- I merged `main` into `feat/05-failures`. The only conflict was in `rule_line` in `solution/lib/nsit/render.py`. I kept main's `rule_sentence` extension and built it on the one public `render.sentence` helper; main's private `_sentence` is gone.
- My first run, `TMPDIR=$(mktemp -d) scripts/test`, passed on Python 3.9 but failed on 3.14: the mktemp folder under the system temp folder was deleted mid-run. Three other worktrees (03-end-conditions, 06-clean, 08-e2e) still have the old e2e test that deletes the system temp folder. I made the folder with `mktemp -d /tmp/nsit05.XXXXXX` instead, and the suite exited 0 on both Pythons. Then I committed the merge.
- `nsit.patterns.check_one_line` fits `--failed`; `check_secret_free` does not, because `--failed` is a command that is redacted before it is matched. Test-first, `--failed` now refuses any control character through `check_one_line`.

**Files changed:**

- `solution/lib/nsit/render.py` (conflict resolution)
- `solution/lib/nsit/features/failures.py`
- `tests/test_failures.py`
- The merge brought in `main`'s changes.

**Where it stands:** Done. The suite exits 0 on Python 3.9.6 and 3.14.2 (215 tests each) with `TMPDIR` set to a mktemp folder under `/tmp`. `./check` passes "no secrets"; its only FAIL is the README, which is expected. Until those three worktrees take the e2e fix, a `TMPDIR` under the system temp folder can still be wiped while they run. Nothing is pushed.
