# Third release remediation (REVIEW-12)

## Their words

> The third pass of the release review is in: `.work/reviews/REVIEW-12.release-third-pass.md` (on `main` once merged; if it is not on your branch yet, read it with `git show review/release-3:.work/reviews/REVIEW-12.release-third-pass.md`). Merge `main` into this branch first (merge commit, no rebase). Remediate with TDD (failing behaviour test first), small coherent commits, `TMPDIR=$(mktemp -d) scripts/test` green on both Pythons before each commit (check its own exit status), never commit failing tests, do not push.
>
> Decided:
> - P1 (blocks): "never keep a secret" wins over prose. After a whole secret word (the list you already use) followed by an explicit `is`, `are`, `was`, `:`, `=`, `->` or `=>`, redact the next token unless it is in a short prose stop list (e.g. valid, invalid, expired, required, missing, wrong, correct, set, unset, stored, hashed, encrypted, rotated, revoked, empty, blank, safe, same, different, changed, ok, fine, out, in, on, the, a, an, not, being, used, needed, shared, public, private, case-sensitive). Keep the REVIEW-11 prose rows intact and redact the REVIEW-10 I1 dictionary-word scenario; table tests on both sides, and the hook-level test (prompt → `remember` with no `--quote`).
> - P2: a word that only the lesson text mentions must not exempt a command from the lesson gate when the lesson kept a fix; exempt only commands that carry the kept fix (or, when no fix was kept, a word the failed command lacked). Tests.
> - P3: fix as the review recommends if each is a narrow change with a test (no redaction of ordinary names after a secret word with no explicit separator; do not merge different failed commands into one).
> - P4: compile the patterns once per call (no per-word compile); a timing test with 50 lessons and a long command.
> - Keep README and `docs/decisions.md` consistent.
>
> Final report: each finding fixed / pushed back (why), commits, tests. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for the third release remediation`.

## What I did

- I merged `main` (which holds REVIEW-12) into `fix/release-review` with a merge commit (`6ac9406`).
- For each finding I first wrote a failing behaviour test. All four reproduced, so I pushed none back.
- P1 (`redact.py`): after an explicit `is/are/was/were`, `:`, `=`, `->` or `=>`, the value is redacted unless it is in the prose stop list. I added `that`, `null`, `rotate`, `injected`, `short-lived` and a few similar words to the list, so the REVIEW-11 prose rows stay intact. The weaker wordings keep the credential test. The hook-level test covers `swordfish`, `SummerTime` and `Letmein`.
- P2 (`failures.py`): when a fix was kept, only following that fix exempts a command. The lesson-word check applies only when no fix was kept.
- P3 (`redact.py`): after a bare space, the value must also be mixed case or 12+ characters. A test shows that a lesson from `kubectl get secret app1-tls` now treats `… billing2-db` as a related command, not the same one.
- P4 (`related.py`): the lesson text is now a word set, and the command's shell words are cached once per hook. 50 lessons against a 20,000-word command took 5.9 s before and is now under the 1.5 s the test allows.
- I tested each commit's exact tree as a snapshot. All four passed `scripts/test` with exit 0 on Python 3.9.6 and 3.14.2 (464 tests at the end). I committed those exact bytes and checked each commit against its snapshot.
- No e2e run was asked for this round, so I did none. No helper agents were used.

## Files changed

- `solution/lib/nsit/redact.py`, `solution/lib/nsit/features/failures.py`, `solution/lib/nsit/related.py`
- `tests/test_redaction.py`, `tests/test_failures.py`
- `README.md` (142 lines), `docs/decisions.md`

## Where it stands

Done. The merge and 4 fix commits are committed, plus this entry; nothing is pushed, and `./check` says all good. The review's suggestion to re-run the `learn`, `remember` and `long-run` e2e scenarios was not part of this request, so it is left to them.
