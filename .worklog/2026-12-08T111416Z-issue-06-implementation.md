# ISSUE-06 implementation: keep the instructions clean

## Their words

> Implement ISSUE-06 in this worktree (branch `feat/06-clean`): `.work/issues/ISSUE-06.clean-instructions.md`.
>
> [pasted: the rest of the brief, about 25 lines: what to read first; how to extend the ISSUE-01 code and ISSUE-03's scanner; the human file list is the scanner's list minus the plugin's own files; keep changes in your own feature modules; put the duplicate and related checks in the record step `remember` and `learn` share; patterns are validated, never redacted; every hook handler is isolated; do not change the session-start protocol text; put the size-cap notice in its own handler; TDD in vertical slices with a commit per green slice; run `scripts/test` and `shellcheck` before each commit and `claude plugin validate` before the last; check every acceptance criterion against real output; the final report's contents; commit the work-log entry on its own. Note: merge `feat/03-end-conditions` once it has its remediation work-log commit, and merge `main` early.]

## What I did

- I merged `main` into the branch first. The merged session-start text was 1649 characters, over the protocol test's 1500 cap. I raised the cap to 1700 in that merge and did not touch the protocol text. Later, after the ISSUE-03 remediation merge, the text was 1494 characters, so I set the cap back to 1500.
- I built the feature test-first, one slice at a time:
  - a `nsit.similarity` module with table tests;
  - a `rule_check` hook in the registry, and `cli.Refused` for exit 3;
  - `features/clean.py`: confirm a duplicate; refuse a related rule or line; `--replaces`, `--replaces-line` and `--force-new`; the cross-file duplicate check registered with `scanner.add_check`; the over-30-rules notice in its own SessionStart handler.
- The checks run inside `remember.keep`, the record step `learn` will share. `update` does not take the new options.
- `persist.rewrite_person_file` writes a person's file back with only the named line removed. Those bytes are not redacted, and the file keeps its mode.
- Three tests from other features recorded many deliberately similar rules in one project (`test_redaction`, `test_until`, `test_scope_patterns`). I gave them distinct texts or `--force-new`.
- An automated security hook flagged two things, and I fixed both: file names are now escaped in refusals, and a `--replaces-line` target that is a symbolic link is refused.
- I merged `feat/03-end-conditions` after its remediation work-log commit. Only `registry.py` conflicted, on my additions.
- I checked every acceptance criterion against real `nsit` output in temporary projects. `scripts/test` passed on Python 3.9.6 and 3.14.2 (265 tests). `shellcheck` and `claude plugin validate solution` passed.
- No helper agents were used.

## Files changed

- `solution/lib/nsit/similarity.py` (new)
- `solution/lib/nsit/features/clean.py` (new)
- `solution/lib/nsit/registry.py`, `solution/lib/nsit/cli.py`, `solution/lib/nsit/persist.py`
- `solution/lib/nsit/features/remember.py`, `solution/lib/nsit/features/lifecycle.py`
- `tests/test_similarity.py`, `tests/test_clean.py` (new)
- `tests/test_redaction.py`, `tests/test_until.py`, `tests/test_scope_patterns.py`, `tests/test_session_start.py` (raised in the first merge, restored in the second)
- Merges brought in `main` (ISSUE-02, e2e) and the ISSUE-03 remediation.

## Where it stands

Done. Every acceptance criterion is met and the suite is green on both Pythons. Waiting for review. `nsit learn` (ISSUE-05) gets the checks once it calls `remember.keep` and `add_rule_arguments`.
