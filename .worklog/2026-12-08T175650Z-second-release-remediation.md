# Second release remediation (REVIEW-11)

## Their words

> The second pass of the release review is on `main`: `.work/reviews/REVIEW-11.release-second-pass.md` (verdict: ship after N1 and N2). Merge `main` into this branch first (merge commit, no rebase). Then remediate with TDD (failing behaviour test first), small coherent commits, `TMPDIR=$(mktemp -d) scripts/test` green on both Pythons before each commit (check its own exit status), never commit failing tests, do not push. Revalidate each finding first; push back if one is wrong.
> - N1 (blocks): `learn --failed` must keep the fix command, and the lesson gate must never deny the lesson's own fix command (or any command that carries the fix).
> - N2 (blocks): restore the nudge for genuine `until` / `instead of` / `for now` decisions (with "here", "in this …", a file name, "until … is done/works"); keep the six ordinary task prompts from REVIEW-10 silent at the Stop gate. Table tests with the review's cases on both sides.
> - N3: said-in-words redaction must not remove ordinary words from rule text and must never fire inside a word; redact only a value that looks like a credential (has a digit or symbol, or is long and mixed) after the key phrase, and keep prose like "the token is valid" intact. Table tests on both sides.
> - N4: cover the other wordings the review lists, within the N3 constraints.
> - N5: a detached HEAD must not end a `merged:` rule; require HEAD to be on a branch other than the named one.
> - N7: fix the remaining Stop-gate false positives the review lists if each fix is a narrow pattern change with a test; otherwise list them as accepted in the README limits.
> - N6: after the fixes, run `python3 e2e/run.py remember clean blocked ends-by-itself learn --tmp-root "$(mktemp -d)"` once for real and commit the appended results.
> - Keep README and `docs/decisions.md` consistent with any behaviour change.
>
> Final report: each finding fixed / pushed back (why), commits, tests and e2e results. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for the second release remediation`.

## What I did

- I merged `main` into `fix/release-review` with a merge commit (`17a28c4`).
- I confirmed each finding with a failing behaviour test before fixing it. All of them reproduced, so I pushed none back.
- N1 (`failures.py`, `related.py`): the session's pending lesson now wins over the ledger entry in `learn --failed`, so the fix is kept. A command that carries a word the lesson names, and the failed command lacks (`test:ci`, `TZ=UTC`), is never denied, even when no fix was kept.
- N5 (`conditions.py`): the fast-forward path needs HEAD on a named branch.
- N2 (`signals.py`): `_TASK` no longer counts `here`, `in this …`, file names or "until … done/works". The review's nine decisions nudge again, and the six REVIEW-10 task prompts never arm the Stop gate. "Use map instead of a for loop here" now gets the nudge (it reads exactly like "Use pnpm instead of npm here"), but never the gate.
- N7 (`signals.py`): complaint verbs, common past tenses and `-ed` words after `always`/`never` are no longer orders, and `no more than` no longer arms the gate. "We decided on Redis last week" is listed as accepted in the README limits.
- N3 (`redact.py`): said-in-words redaction now matches only whole words and only credential-looking values, and keeps the sentence's trailing punctuation. Patterns like `--when-prompt 'token is expired'` are accepted again.
- N4 (`redact.py`): added the qualifier, `->`/`=>`, comma, plain space, list and "X as the password" wordings.
- The full suite caught two problems in my first N4 draft, and both were fixed before the commit:
  - a quadratic `as the password` pattern;
  - `Unexpected token '='` being redacted.
- I tested each commit's exact tree as a snapshot, several at once. Each passed `scripts/test` with exit 0 on Python 3.9.6 and 3.14.2. I then committed those bytes and checked each commit against its snapshot.
- I ran the five e2e scenarios once: 40/40 passed, results committed.
- No helper agents were used.

## Files changed

- `solution/lib/nsit/features/failures.py`, `solution/lib/nsit/related.py`, `solution/lib/nsit/conditions.py`, `solution/lib/nsit/signals.py`, `solution/lib/nsit/redact.py`
- `tests/test_failures.py`, `tests/test_until.py`, `tests/test_signals.py`, `tests/test_gates.py`, `tests/test_redaction.py`
- `README.md`, `docs/decisions.md`
- `e2e/results/2026-12-08-{remember,clean,blocked,ends-by-itself,learn}.md`

## Where it stands

Done. The merge, 6 fix commits and the e2e results are committed, plus this entry; nothing is pushed, and `./check` says all good. `long-run` was not re-run: it was not in the requested list.
