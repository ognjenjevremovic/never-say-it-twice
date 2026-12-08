# Merge main into ISSUE-04

## Their words

> ISSUE-02 is now remediated and merged into `main`, together with a fix for a test that deleted the system temp folder (it caused the flaky Python 3.9 error you saw: other worktrees' test runs were wiping `$TMPDIR`). Merge `main` into this branch now (merge commit, no rebase). Reconcile to ONE copy of each shared piece, keeping `main`'s versions and adapting enforcement to them: `solution/lib/nsit/globs.py` (`matches`, `validate` — make sure `--block-paths` keeps accepting brace globs and refusing bad ones through it), `nsit/patterns.py` (the "looks like it holds a secret" refusal: use the shared one if it covers your case, drop duplicates), `rule_sentence` in `registry.py`/`render.py`, and `tests/test_globs.py`. Then run `TMPDIR=$(mktemp -d) scripts/test` and make it green on both Pythons, checking the suite's own exit status before you commit anything. Add one cross-feature behaviour test: a rule with both `--paths 'src/checkout/**'` and `--block-paths 'src/checkout/**'` denies a `Write` there with the block message (the scope gate must not deny first with a different message; if it does, make the block take precedence). Final report: conflicts and how each was resolved, tests with results. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for merging main into ISSUE-04`.

## What I did

- I merged `main` with a merge commit (`735c00a`). There were four conflicts: `globs.py` and `tests/test_globs.py` (add/add), and `registry.py` and `render.py` (`rule_sentence`). I took `main`'s version of all four. They are now byte-identical to `main`, as is `patterns.py`.
- I adapted `features/enforce.py`: `--block-paths` goes through `globs.parse` (top-level comma split plus the shared `validate`, which also does the secret and one-line checks), and block/detect regexes use `patterns.check_one_line` and `patterns.check_secret_free`. I removed my own split and secret refusal. One test case changed: `src/**,,` is now accepted with the empty item dropped, as `--paths` does.
- My first `TMPDIR=$(mktemp -d) scripts/test` run failed on Python 3.9 with 101 errors: my temp folder, inside the system temp folder, disappeared mid-run. Only the `fix-e2e` worktree carries the cleanup fix; the 03, 05, 06 and 08 worktrees do not, so their runs can still delete the system temp folder. I checked that this branch has the fixed code. I reran with `TMPDIR` under `/tmp` (`mktemp -d /tmp/nsit04.XXXXXX`), and it exited 0 on both Pythons before I committed the merge.
- Cross-feature test: the rule with `--paths` and `--block-paths` on `src/checkout/**` got the block reason joined with the scope gate's "shown once per session" text. I added a `final` flag on denies to the dispatcher's merge (a final deny drops the other denies' reasons), and enforcement marks its blocks final. Commit `783ff49`, test first.
- No helper agents were used.

## Files changed

- `solution/lib/nsit/features/enforce.py`, `solution/lib/nsit/dispatch.py`, `tests/test_enforce.py`
- conflict files taken from `main`: `solution/lib/nsit/globs.py`, `registry.py`, `render.py`, `tests/test_globs.py`
- `.worklog/2026-12-08T103143Z-merge-main-into-issue-04.md`

## Where it stands

Done. The branch holds `main` plus ISSUE-04. `scripts/test` exits 0 with 215 tests on Python 3.9.6 and 3.14.2 (with `TMPDIR` under `/tmp`). Until the other worktrees merge the temp-folder fix, a `TMPDIR` inside the system temp folder can still be wiped by their runs.
