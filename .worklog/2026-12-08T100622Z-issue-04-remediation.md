# ISSUE-04 remediation

## Their words

> The independent review of ISSUE-04 is in: `.work/reviews/REVIEW-04.enforcement.md`. Verdict: changes required.
>
> Step 1: merge the remediated ISSUE-01 and the ISSUE-02 scope work into this branch with merge commits, in this order: `git merge feat/01-foundation` (or `main` if it is ahead), then `git merge feat/02-scope`. ISSUE-02 owns `solution/lib/nsit/globs.py` (`matches(path, globs)` plus a public `validate(globs)`): keep ISSUE-02's module as the single copy and adapt your code to it; keep ISSUE-01's infrastructure (isolated handlers, locked session-state updates, rule files rebuilt inside each ledger transaction). Do not rebase. Run `scripts/test` green before continuing. If `feat/02-scope` is still being remediated when you get here (check `git log feat/02-scope -1` for a `chore(worklog): Add entry for ISSUE-02 remediation` commit), wait by merging only ISSUE-01 now and say so in the report.
>
> Step 2: remediate with TDD (failing behaviour test first), small coherent commits, `scripts/test` green on both Pythons before each commit. Revalidate each finding first; push back if one is wrong.
> - I-1: an invalid glob is refused at record time (exit 2) through the shared `globs.validate`; at hook time a broken glob in a hand-edited ledger skips only that glob (logged), never every block.
> - I-2 (decided): patterns are validated, never redacted. Keep block/detect regexes and block globs out of redaction; if redaction would change a pattern, refuse it with exit 2: `This pattern looks like it holds a secret; write it without the secret.`
> - I-3: accept brace globs in `--block-paths` (shared validator).
> - I-4: resolve symlinks inside the project before matching blocked paths; a path that resolves outside the project is ignored.
> - M-1: redact before capping the stored break command.
> - M-2: re-render under the lock (use ISSUE-01's in-transaction rebuild).
> - M-3: `globs` is a public deep module with a stable interface (PRD lists table-tested pure modules); keep its table tests and say so in one line of the report unless you find a real private-function test.
> - M-4: on case-insensitive filesystems, compare case-folded paths when the project root reports case-insensitivity (detect by checking whether the root path upper-cased resolves to the same inode); test with a stubbed detection.
> - When ISSUE-03 is merged into this branch later, the until+block interplay test comes with ISSUE-09; keep the hook point you left.
>
> Final report: each finding fixed / pushed back (why), merges and conflicts, commits, tests with results. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for ISSUE-04 remediation`.

## What I did

- I merged `main` (it is ahead of `feat/01-foundation` and holds the remediated ISSUE-01) with a merge commit; there were no conflicts, and `scripts/test` was green afterwards. I did not merge `feat/02-scope`: its last commit is the review work-log, not a remediation commit, and its worktree has uncommitted changes, so it is still being remediated.
- Because ISSUE-02's `validate(globs)` is not committed yet, I replaced my `globs.py` with ISSUE-02's committed module and added `validate(globs)` (a list of globs; raises `ValueError`). Enforcement now uses only `globs.matches` and `globs.validate`.
- I revalidated every finding against the merged code; all held. I fixed each one test-first: I-1 and I-3 together (shared validation, top-level comma split, a broken stored glob logged and skipped), I-2 (patterns that redaction would change are refused with the exact message), I-4 (path matched by the name used and by its symlink target; outside the project is ignored), plus a follow-up from a security-hook note (`link/..` resolved after the symlink), M-1 (redact before cap), M-2 (removed my render after the lock; the transaction renders under it), and M-4 (case-folding when the root reports case-insensitivity; `NSIT_CASE_INSENSITIVE` stubs the check in tests). M-3: I kept the glob table tests.
- My commit `0b46808` (M-1) went in after a `scripts/test` run that showed an ERROR in `tests.test_guard` on Python 3.9. My commit chain checked `grep`'s exit status instead of the suite's. The test is ISSUE-01's, and the error did not come back in 5 isolated runs. Two more intermittent failures appeared under load (load average about 7 from other worktrees), one in `EnforcedLineTest` and one where the 3.9 run printed no summary. None reproduced in isolated or parallel reruns. From then on I checked the real exit status, and every later commit followed a run that exited 0.
- No helper agents were used.

## Files changed

- `solution/lib/nsit/globs.py` (now ISSUE-02's module plus `validate`)
- `solution/lib/nsit/features/enforce.py`
- `tests/test_enforce.py`, `tests/test_globs.py`
- `.worklog/2026-12-08T100622Z-issue-04-remediation.md`
- plus everything the `main` merge brought in

## Where it stands

All review findings are fixed. Waiting on ISSUE-02: `feat/02-scope` still has to be merged once its remediation lands, and at that point its `globs.py` should replace mine (mine already matches its committed version, plus `validate`). `registry.py`/`render.py` (`rule_sentence`) and `tests/test_globs.py` will need a small reconcile then. AC3's until-part still waits for ISSUE-03; the `ended_before_block` hook point is kept.
