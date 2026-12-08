# Merge main into ISSUE-03

## Their words

> `main` now holds ISSUE-02, ISSUE-04, ISSUE-05 and its own fix for the temp-folder test (`fix(e2e): Stop the keep test deleting the system temp folder, and add --tmp-root`). Merging this branch into `main` conflicts in `tests/test_e2e_runner.py`. Merge `main` into this branch now (merge commit, no rebase): keep `main`'s version of the e2e cleanup fix (`--tmp-root`, kept copy inside the test's own folder) and drop your duplicate; resolve any other conflict keeping one copy of every shared piece (`registry.py`/`render.py` sentence hooks, `docs/decisions.md` entries from both sides, the session-start protocol paragraphs — ISSUE-09 will consolidate the protocol, so for now just keep every option named and the existing length test green, raising its limit only if you must and saying so). Make `TMPDIR=$(mktemp -d) scripts/test` green on both Pythons, checking the suite's own exit status before committing. Final report: conflicts and resolutions, tests with results. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for merging main into ISSUE-03`.

## What I did

- I merged `main` into `feat/03-end-conditions` with a merge commit (`7adf78a`).
- The only textual conflict was `tests/test_e2e_runner.py`. I took `main`'s version and dropped my duplicate fix; the file now matches `main` exactly.
- I checked the files that merged without conflicts:
  - `registry.py` and `render.py` each have one copy of the sentence hooks.
  - Every `docs/decisions.md` heading and entry from both sides is present.
  - The protocol paragraphs are intact.
- The session-start context is 1494 characters. It names `--paths`, `--when-command`, `--when-prompt`, `--until`, `nsit update`, `nsit learn` and `nsit retire`, and the length test passes without raising its limit. The enforcement options (`--block-command`, `--block-paths`, `--detect-command`) were never in the session-start context on `main` either, so I left them for ISSUE-09.
- I ran `TMPDIR=$(mktemp -d) scripts/test`: exit status 0, 315 tests OK on Python 3.9.6 and 3.14.2, shellcheck and plugin validation passed.

## Files changed

- Merge from `main`: ISSUE-04 and ISSUE-05 code and tests, and the e2e runner and its test.

## Where it stands

Done. The branch merges cleanly into `main` now. Not pushed.
