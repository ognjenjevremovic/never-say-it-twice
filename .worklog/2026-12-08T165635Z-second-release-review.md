# Second release review

## Their words

> Second pass of the release review (branch `review/release-2`, equal to `main`). The first pass is `.work/reviews/REVIEW-10.release.md`; its remediation is the range `2202e05..887e372` (merge `887e372`). You did not write this code; review it cold and read-only (no code changes).
>
> 1. For every finding in REVIEW-10 (I1–I4, M1–M7), reproduce the original failure scenario against the current code and state fixed / not fixed with the command and output.
> 2. Inspect the remediation diff (`git diff 2202e05..887e372`) for regressions: behaviour changed beyond the finding, new false positives (the Stop gate and nudge, the lesson gate on related commands, the redaction of secrets said in words — check it does not redact ordinary prose such as "the token is valid", "the secret is out" in a way that destroys meaning, and record what it does), Python 3.9 compatibility, hooks exiting non-zero or printing invalid JSON, files written outside the project.
> 3. Run `TMPDIR=$(mktemp -d) scripts/test`, `./check`, `claude plugin validate .`, `claude plugin validate solution`, and `git diff --check 2202e05..887e372`.
>
> Write `.work/reviews/REVIEW-11.release-second-pass.md`: verdict; REVIEW-10 finding table (fixed / not fixed, evidence); new findings by severity (file:line, reproduction, impact, fix, blocks or not); evidence; final verdict. Commit only that file: `docs(review): Add the second pass of the release review`. Then write your work-log entry and commit it on its own: `chore(worklog): Add entry for the second release review`.

## What I did

- I read REVIEW-10, the remediation diff and its worklog entry. I changed no code.
- I wrote throwaway Python scripts in a temp folder that drive `bin/nsit` and `nsit hook` against temp git projects. I ran each REVIEW-10 scenario on the current code, and on the pre-remediation plugin (unpacked from `2202e05` with `git archive`) for comparison.
- Fixed: I1, I2, I3, M1, M2, M3, M4, M6 and M7. I4 is fixed for `learn` and `long-run` only. M5 (demo video TBD) is not fixed.
- New findings:
  - N1, blocks: `learn --failed` drops the fix, so the lesson gate then denies the fix command itself.
  - N2, blocks: decisions with "until … is done", "here", "in this project" or a file name now get no nudge and no Stop gate.
  - N3: the said-in-words redaction removes the next word in ordinary prose, including the rule text ("Passwords are [redacted] with bcrypt"), and fires inside words such as "tokenizer".
  - Minor: N4 (other password wordings still kept), N5 (a detached HEAD at the branch tip ends a `merged:` rule), N6 (most e2e scenarios predate the changes) and N7 (remaining Stop-gate false positives).
- Clean:
  - the lesson gate showed no false positives on ordinary commands;
  - every module compiles on Python 3.9;
  - 96 odd hook inputs on both Pythons all gave rc 0 with valid JSON or nothing;
  - nothing was written to the home folder;
  - redaction stays linear on 1 MB inputs.
- I ran the asked checks: `scripts/test` (451 tests OK on 3.9.6 and 3.14.2, rc 0), `./check` (all good), both `claude plugin validate` runs (passed) and `git diff --check` (clean).
- I wrote REVIEW-11 and committed it alone (`c6b7c97`). No helper agents were used.

## Files changed

- `.work/reviews/REVIEW-11.release-second-pass.md`
- this entry

## Where it stands

Done. The verdict is to ship after N1 and N2 are fixed, then re-run the `remember`, `ends-by-itself`, `learn` and `long-run` e2e scenarios. Nothing is pushed.
