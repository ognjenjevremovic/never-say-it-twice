# ISSUE-05: learn from failures

**Their words:**

> Implement ISSUE-05 in this worktree (branch `feat/05-failures`): `.work/issues/ISSUE-05.learn-from-failures.md`.
>
> [pasted: the rest of the task brief: what to read first, how to work (TDD, redaction, commits, checks), the final report's shape, the rewritten `nsit` command form to recognise, and a note about merging `feat/01-foundation` and never passing patterns through redaction; about 25 lines]

**What I did:**

- I read the issue, PRD-01, design record Q10, the harness facts, ISSUE-07 and ISSUE-09, and the code on the branch. I worked alone, with no helper agents.
- I built the feature test-first in six slices, each committed green with its tests: the public relatedness function (`nsit/related.py`, 18-row table); keeping failures in session state and counting them in the ledger; pairing a related working command into `pending_lessons`; `nsit learn`; denying a lesson's failed command once per session, plus the `Known:` note; and the session-start notice for repeated failures.
- I found that my test helper `fail` shadowed `TestCase.fail`, so a failing assertion would have passed silently. I renamed it in the third slice and re-ran the second slice's tests, which pass for real.
- I merged `feat/01-foundation` (locked session state, handlers run in isolation, recorded-turn marker set in PostToolUse) with a merge commit. There were no conflicts and the suite passes after the merge.
- I checked every acceptance criterion with a scripted run of real `nsit` and `nsit hook` calls against a scratch project in /tmp, then deleted the scratch project.

**Files changed:**

- `solution/lib/nsit/related.py` (new)
- `solution/lib/nsit/features/failures.py` (new)
- `tests/test_relatedness.py` (new)
- `tests/test_failures.py` (new)
- The merge brought in `feat/01-foundation`'s changes.

**Where it stands:** Done. `scripts/test` passes on Python 3.9.6 and 3.14.2 (112 tests), and shellcheck and `claude plugin validate` are clean. Nothing is pushed. The feature waits for review and for ISSUE-07 to read `pending_lessons`.
