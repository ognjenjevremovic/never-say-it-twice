# ISSUE-03: end conditions, retire/update and the staleness scanner

## Their words

> Implement ISSUE-03 in this worktree (branch `feat/03-end-conditions`): `.work/issues/ISSUE-03.end-conditions-and-staleness.md`.
>
> Read first: the issue; `.work/prds/PRD-01 - project-memory-plugin.md`; `.work/grills/project-memory-plugin.md` (Q5, Q6); `.work/research/harness-facts.md`; and the code already on `main` (ISSUE-01 built the dispatcher, feature registry, ledger store, redaction, renderer, session state and CLI: extend them, do not duplicate them). ISSUE-02 (scope, owns `solution/lib/nsit/globs.py` with `matches(path, globs)`), ISSUE-04 (enforcement) and ISSUE-05 (failure learning) are being built or merged in parallel; keep your changes in your own feature module(s). Export the single-rule end-condition check as a public function and name it in your report, because ISSUE-04 re-checks a rule before it blocks. Make the staleness scanner a module other features can add checks to (ISSUE-06 adds a duplicate-line check): a list of check functions that each return findings shaped `{file, line, problem, suggestion}`. For the folder-rule check (globs matching no file), use `nsit.globs.matches` if it exists on your branch; otherwise write the check against a tiny local matcher and say so in your report. The design is locked; if you find a contradiction or a gap, choose the option closest to the design record, list it under "Deviations" in your final report, and keep going.
>
> How to work:
> - TDD, one vertical slice at a time: one failing behaviour test through `solution/bin/nsit` or `nsit hook <event>` against a temporary project, the least code to pass, refactor while green. Put this feature in its own module(s) and register it, so shared files change by a line or two.
> - Every persisted string goes through the existing redaction function. Python 3.9 compatible. No network.
> - Commit each green slice with its tests: `type(scope): Sentence-case description`. Never commit failing tests. Do not push, rebase or squash.
> - Before each commit run `scripts/test` (both Pythons) and `shellcheck solution/bin/nsit`; before the last one also `claude plugin validate solution`.
> - At the end, check every acceptance criterion in the issue one by one against real command output.
>
> Final report (your last message): acceptance criteria with evidence (command + result), commits, test/lint commands run, deviations, open risks. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for ISSUE-03 implementation`.
>
>
> Note: ISSUE-01 is still being remediated on `feat/01-foundation` (redaction internals, handler isolation, a locked session-state update API, the PostToolUse "recorded this turn" marker). When it finishes, merge `feat/01-foundation` (or `main`, once it is merged there) into your branch with a merge commit and resolve conflicts; do not rebase. Patterns (globs and regexes) must never be passed through redaction: validate them, and refuse a pattern that redaction would change (exit 2, with a message saying it looks like it holds a secret). The issue files are on `main`: read them with `git show main:<path>` if they are missing here.

## What I did

- I read the issue, the PRD, design record Q5/Q6, the harness facts and the ISSUE-01 code, and looked at the ISSUE-02 and ISSUE-04 branches to avoid clashing with their registry, render and glob changes.
- I built it test-first in slices, committing each one green on both Pythons:
  - `--until` with its baseline and an `Ends:` sentence;
  - condition checks shown in `nsit check`;
  - ending met rules at SessionStart and UserPromptSubmit;
  - `nsit retire` and `nsit update`;
  - the scanner and its five checks;
  - reporting at SessionStart and after moves, once per session.
- I added `rule_sentence` to the registry and renderer, copied word for word from ISSUE-02's branch so the merge stays clean.
- I acted on three automated security-review notes from a hook:
  - I check a hand-edited condition again before it reaches git.
  - Evidence never includes a commit subject.
  - Make patterns are matched without building regexes, and control characters in findings are escaped.
- I merged `main`, which now has the remediated ISSUE-01, with a merge commit and no conflicts. Then I dropped my own re-render calls, because the ledger transaction now re-renders.
- I checked each acceptance criterion against real `nsit` and `nsit hook` output in a scratch project outside the repo. No helper agents were used.

## Files changed

- solution/lib/nsit/conditions.py, solution/lib/nsit/scanner.py (new)
- solution/lib/nsit/features/expiry.py, lifecycle.py, check.py, staleness.py (new)
- solution/lib/nsit/registry.py, solution/lib/nsit/render.py (`rule_sentence`)
- tests/test_until.py, tests/test_lifecycle.py, tests/test_scanner.py, tests/test_staleness_report.py (new)
- the merge from `main` brought in ISSUE-01's remediation files

## Where it stands

Done. Every acceptance criterion passes and `scripts/test` is green on Python 3.9 and 3.14. Not pushed. Open points are in the final report: the session-start context budget, and the local glob matcher until ISSUE-02 or ISSUE-04 is merged.
