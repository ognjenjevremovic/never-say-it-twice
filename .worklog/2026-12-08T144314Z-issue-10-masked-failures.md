**Their words:**
Implement ISSUE-10 in this worktree (branch `feat/10-masked-failures`): `.work/issues/ISSUE-10.masked-failures.md`.

Read first: the issue; `.work/prds/PRD-01 - project-memory-plugin.md`; `.work/grills/project-memory-plugin.md` (Q10); `.work/research/harness-facts.md`; and the code already on `main` (ISSUE-01 built the dispatcher, feature registry, ledger store, redaction, renderer, session state and CLI: extend them, do not duplicate them). ISSUE-09 (integration) is changing `solution/lib/nsit/related.py` and parts of the failures feature at the same time; put masked-failure detection in its own module and call the failures feature's existing public functions to record a failure, so the merge stays small. When `feat/09-integration` gets its `chore(worklog): Add entry for ISSUE-09` commit (or lands on `main`), merge it in (merge commit, no rebase). Run the suite as `TMPDIR=$(mktemp -d) scripts/test` and check its own exit status before every commit. The design is locked; if you find a contradiction or a gap, choose the option closest to the design record, list it under "Deviations" in your final report, and keep going.

How to work:
- TDD, one vertical slice at a time: one failing behaviour test through `solution/bin/nsit` or `nsit hook <event>` against a temporary project, the least code to pass, refactor while green. Put this feature in its own module(s) and register it, so shared files change by a line or two.
- Every persisted string goes through the existing redaction function. Python 3.9 compatible. No network.
- Commit each green slice with its tests: `type(scope): Sentence-case description`. Never commit failing tests. Do not push, rebase or squash.
- Before each commit run `scripts/test` (both Pythons) and `shellcheck solution/bin/nsit`; before the last one also `claude plugin validate solution`.
- At the end, check every acceptance criterion in the issue one by one against real command output.

Final report (your last message): acceptance criteria with evidence (command + result), commits, test/lint commands run, deviations, open risks. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for ISSUE-10 implementation`.

**What I did:**
- I read the issue, Q10 of the design record, the harness facts, the failures feature, `related.py` and ISSUE-09's diff to the failures code. No helper agents were used.
- I wrote a 29-case table test through `nsit hook post-tool-use` (red), then added `solution/lib/nsit/masked.py` (the detector) and `solution/lib/nsit/features/masked.py` (PostToolUse, order 40, records through `failures.keep_failure`). The table stayed red because `pair_fix` then dropped the new failure as "the same command works now", so I added a one-line guard in `failures.pair_fix`: a masked failure is never taken as a fix.
- I added behaviour tests for the ledger count, stderr, interrupts, redaction and capping, and the known-lesson context. These passed on first run because the code was already there.
- I committed that slice after a green `scripts/test` on both Pythons.
- I wrote the acceptance fail-then-fix test. It was red on `main` because `npm test` → `npm run test:ci` only pairs with ISSUE-09's `name:variant` rule. I waited for ISSUE-09's worklog commit, then merged `feat/09-integration` with a merge commit (no conflicts). I made that merge commit before running the suite on it; the run straight after was green, on 420 tests.
- I committed the acceptance test, recorded the interpretation choices in `docs/decisions.md` as part of D10, and checked every acceptance criterion by hand in a scratch project in /tmp.

**Files changed:**
- solution/lib/nsit/masked.py (new)
- solution/lib/nsit/features/masked.py (new)
- solution/lib/nsit/features/failures.py (import plus one condition)
- tests/test_masked_failures.py (new)
- docs/decisions.md
- plus the files that came in with the ISSUE-09 merge

**Where it stands:** done. All three acceptance criteria are checked against real hook and CLI output; the suite is green on Python 3.9.6 and 3.14.2; shellcheck and `claude plugin validate` pass. Nothing pushed.
