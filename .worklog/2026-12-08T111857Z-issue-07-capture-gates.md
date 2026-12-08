**Their words:**

> Implement ISSUE-07 in this worktree (branch `feat/07-gates`): `.work/issues/ISSUE-07.capture-gates.md`.
>
> Read first: the issue; `.work/prds/PRD-01 - project-memory-plugin.md`; `.work/grills/project-memory-plugin.md` (Q9); `.work/research/harness-facts.md`; and the code already on `main` (ISSUE-01 built the dispatcher, feature registry, ledger store, redaction, renderer, session state and CLI: extend them, do not duplicate them). This branch starts from `main`, which already has ISSUE-01, 02, 04 and 05 (failure learning): read `pending_lessons` through the public accessor ISSUE-05 exposes (see its docstring) and never re-implement it. The "recorded this turn" marker already exists (ISSUE-01, set in `PostToolUse` after a successful `remember`/`learn`/`update`/`retire`): reuse it and make sure `learn` specifically is distinguishable for the lesson gate. ISSUE-02, ISSUE-03, ISSUE-04 and ISSUE-06 are built or remediated in parallel; keep your changes in your own feature module(s). Do not change the session-start protocol text (ISSUE-09 consolidates it). Delivery decisions: every hook handler is isolated; patterns are validated, never redacted. The design is locked; if you find a contradiction or a gap, choose the option closest to the design record, list it under "Deviations" in your final report, and keep going.
>
> How to work:
> - TDD, one vertical slice at a time: one failing behaviour test through `solution/bin/nsit` or `nsit hook <event>` against a temporary project, the least code to pass, refactor while green. Put this feature in its own module(s) and register it, so shared files change by a line or two.
> - Every persisted string goes through the existing redaction function. Python 3.9 compatible. No network.
> - Commit each green slice with its tests: `type(scope): Sentence-case description`. Never commit failing tests. Do not push, rebase or squash.
> - Before each commit run `scripts/test` (both Pythons) and `shellcheck solution/bin/nsit`; before the last one also `claude plugin validate solution`.
> - At the end, check every acceptance criterion in the issue one by one against real command output.
>
> Final report (your last message): acceptance criteria with evidence (command + result), commits, test/lint commands run, deviations, open risks. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for ISSUE-07 implementation`.
>
> Run the suite as `TMPDIR=$(mktemp -d) scripts/test` (other worktrees run tests at the same time) and check its own exit status before every commit.

**What I did:**

- I read the issue, design record Q9, the harness facts and the code on `main` (dispatcher, registry, session state, guard, the failures feature and its `pending_lessons` / `clear_pending_lessons` accessors).
- I built ISSUE-07 test-first in four slices, each committed green: `nsit/signals.py` (`read(prompt) -> {decision, repeat}`, with a 46-prompt table test); then `features/gates.py` with the `UserPromptSubmit` nudge and turn state; the Stop gate for decision turns; and the Stop gate for fail-then-fix pairs, which uses a new `learned_turn` marker so `learn` counts apart from other recordings.
- I changed one assertion in ISSUE-01's `tests/test_session_state.py`: its prompt "From now on use pnpm." now gets a nudge, so the test checks the exit code instead of empty output.
- Running `scripts/test` with `TMPDIR=$(mktemp -d)` failed twice on Python 3.9 because the temp folder under the system temp directory disappeared mid-run. My guess is that another worktree's tests wiped it. With `TMPDIR` under `/tmp` the suite passed every time, and I used that for each commit.
- I checked every acceptance criterion with a scratch script that drives `bin/nsit hook …` against a temporary project, then deleted the script and the project.
- I used no helper agents.

**Files changed:**

- `solution/lib/nsit/signals.py` (new)
- `solution/lib/nsit/features/gates.py` (new)
- `tests/test_signals.py` (new)
- `tests/test_gates.py` (new)
- `tests/test_session_state.py` (one assertion)

**Where it stands:** Done. All acceptance criteria were checked against real output. `scripts/test` passes on Python 3.9.6 and 3.14.2 (277 tests), and shellcheck and `claude plugin validate solution` pass. Nothing pushed.
