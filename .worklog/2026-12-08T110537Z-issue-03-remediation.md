# ISSUE-03 remediation after REVIEW-03

## Their words

> The independent review of ISSUE-03 is in: `.work/reviews/REVIEW-03.end-conditions-and-staleness.md`. Verdict: changes required. First merge `main` into this branch (merge commit, no rebase; `main` now has ISSUE-02 with the shared `nsit.globs` (`matches`, `validate`) and `nsit.patterns`): switch the folder-rule check to `nsit.globs.matches` and drop any local matcher; keep `scripts/test` green. Then remediate with TDD (failing behaviour test first), small coherent commits, `scripts/test` green on both Pythons before each commit. Revalidate each finding against the code first; push back in your report if one is wrong.
> - I1: `merged:<branch>` must end only on a merge OF that branch INTO the current line: match merge subjects that name the branch as the source (`Merge branch '<b>'`, `Merge pull request #N from <owner>/<b>`, `Merge remote-tracking branch 'origin/<b>'`) with exact branch-name boundaries, never `into <b>` and never a longer name containing `<b>`. Table tests for each form and each false positive in the review.
> - I2: no false positives for correct instructions. Package-manager built-ins and lifecycle commands, `npx`/`pnpm dlx`/`yarn dlx` invocations, `run` with flags, scripts defined in workspace packages if `pnpm-workspace.yaml`/`workspaces` exist (skip the script check in workspaces rather than guess), and every case listed in the review must stay silent; suggestions must never propose an edit that would break a correct instruction (if unsure, report nothing). Add the review's cases to the fixtures.
> - I3: tags are compared as stored without redaction (tags are not secrets; refuse a tag glob that redaction would change, like other patterns).
> - I4: a condition whose baseline commit is missing (history rewritten, shallow clone) falls back to evaluating from the rule's creation time (`git log --since`) and says so in `nsit check`; never silently never-met.
> - M1: one bad `exists:`/`gone:` path is skipped and logged; other rules still end; `nsit check` exits 0.
> - M2: the folder-rule finding skips rules scoped to skipped folders and suggests only options that exist (`nsit update <id> --paths …` or `nsit retire <id>`).
> - M3: compute "inside a work tree" once per hook call.
>
> Final report: each finding fixed / pushed back (why), merge notes, commits, tests with results. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for ISSUE-03 remediation`.

## What I did

- **Merged `main` with a merge commit.** I took main's side of the `registry.py` conflict, switched the folder-rule check to `nsit.globs.matches` and removed the local matcher. I also folded the `--until` protocol line into the shared protocol sentence, because ISSUE-02's paragraph pushed the session-start context past the 1500-character test.
- **Found what made the suite fail at random on Python 3.9.** `tests/test_e2e_runner.py`, from main, cleaned up with `rmtree(root.parent)`, which is the whole system temp folder. That deleted the temporary projects of every concurrently running suite. I fixed it in this branch. Worktrees `06-clean` and `08-e2e` still have the bug and were running suites at the time, so I ran my suite with a private `TMPDIR`.
- **Remediated each finding test-first, after checking it against the code:**
  - I1: strict merge-subject matching, with a table of forms and false positives.
  - I2: narrowed scanner, with the review's fixture and extra silent cases.
  - I3: tag fingerprints instead of tag names.
  - M1: `OSError` on a path condition is logged and skipped.
  - I4: creation-time fallback, with a note in `nsit check`.
  - M3: one git context per call, pinned with a fake-`git` test.
  - M2: skipped-folder rules are left out, and the walk is capped.
- **Recorded the narrowed rules in `docs/decisions.md` (D15)** and replayed the review's I1 and I3 reproductions by hand.
- No helper agents were used.

## Files changed

- Merge from main: many files, including the registry conflict.
- solution/lib/nsit/conditions.py, scanner.py, features/expiry.py, features/protocol.py
- tests/test_until.py, tests/test_scanner.py, tests/test_staleness_report.py, tests/test_e2e_runner.py
- docs/decisions.md

## Where it stands

Done: all seven findings are fixed, none pushed back. `scripts/test` gives 239 tests OK on Python 3.9 and 3.14 with a private `TMPDIR`. Not pushed. The `rmtree(root.parent)` bug still needs fixing on main and in the 06 and 08 worktrees.
