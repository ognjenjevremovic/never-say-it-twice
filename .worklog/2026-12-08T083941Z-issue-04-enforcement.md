# ISSUE-04: enforcement

## Their words

> Implement ISSUE-04 in this worktree (branch `feat/04-enforcement`): `.work/issues/ISSUE-04.enforcement.md`.
>
> Read first: the issue; `.work/prds/PRD-01 - project-memory-plugin.md`; `.work/grills/project-memory-plugin.md` (Q8); `.work/research/harness-facts.md`; and the code already on `main` (ISSUE-01 built the dispatcher, feature registry, ledger store, redaction, renderer, session state and CLI: extend them, do not duplicate them). ISSUE-02 (scope) and ISSUE-04 (enforcement) are being built at the same time in other worktrees, both on top of ISSUE-01; keep your changes inside your own feature module(s) and touch shared files only where you must. ISSUE-02 owns the shared glob matcher (`solution/lib/nsit/globs.py`, public function `matches(path, globs)`): create a module with exactly that path and signature (gitignore-style `*`, `**`, `**/`, `{a,b}`, bare names match at any depth), so the later merge keeps one copy. ISSUE-03 (end conditions) is not built yet: leave a clearly named hook point where a rule's end condition will be re-checked before a block. The design is locked; if you find a contradiction or a gap, choose the option closest to the design record, list it under "Deviations" in your final report, and keep going.
>
> How to work:
> - TDD, one vertical slice at a time: one failing behaviour test through `solution/bin/nsit` or `nsit hook <event>` against a temporary project, the least code to pass, refactor while green. Put this feature in its own module(s) and register it, so shared files change by a line or two.
> - Every persisted string goes through the existing redaction function. Python 3.9 compatible. No network.
> - Commit each green slice with its tests: `type(scope): Sentence-case description`. Never commit failing tests. Do not push, rebase or squash.
> - Before each commit run `scripts/test` (both Pythons) and `shellcheck solution/bin/nsit`; before the last one also `claude plugin validate solution`.
> - At the end, check every acceptance criterion in the issue one by one against real command output.
>
> Final report (your last message): acceptance criteria with evidence (command + result), commits, test/lint commands run, deviations, open risks. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for ISSUE-04 implementation`.

## What I did

- I found that the issue file is not in this worktree (the branch is based on ISSUE-01, before the issues were added to `main`), so I read it with `git show main:.work/issues/ISSUE-04.enforcement.md`, together with the PRD, the design record, the harness facts, ISSUE-02/03 and the ISSUE-01 code.
- I built the feature test-first in a new module `solution/lib/nsit/features/enforce.py`: `--block-command`, `--detect-command` (remind once, then block, counted in the ledger across sessions, history `broken` and `escalated`), `--block-paths` for Write/Edit/MultiEdit/NotebookEdit, the deny reason, the reminder, and the `Enforced: … are blocked.` sentence. `nsit` commands the plugin approves are never blocked.
- I added `solution/lib/nsit/globs.py` with `matches(path, globs)` and a table test of 29 cases.
- I added a small registry hook, `rule_sentence`, and used it in `render.rule_line`, so a feature can add a sentence after the reason (shared files: about 15 lines).
- I left `ended_before_block(ctx, rule)` in `enforce.py` as the point where ISSUE-03 re-checks a rule's end condition before it blocks or counts a break.
- I acted on parts of automated security-hook feedback: the break decision is made again under the ledger lock, both path keys are checked, and `**` matches names with a newline. I also fixed a gap I found while checking by hand: a command that another rule already blocks no longer counts as a break.
- I checked each acceptance criterion with scratch scripts against real `nsit` and `nsit hook pre-tool-use` output. No helper agents were used.

## Files changed

- `solution/lib/nsit/features/enforce.py` (new)
- `solution/lib/nsit/globs.py` (new)
- `solution/lib/nsit/registry.py`, `solution/lib/nsit/render.py` (the `rule_sentence` hook)
- `tests/test_enforce.py`, `tests/test_globs.py` (new)
- `.worklog/2026-12-08T083941Z-issue-04-enforcement.md`

## Where it stands

Mostly done; 7 commits, `scripts/test` green on Python 3.9.6 and 3.14.2, shellcheck and `claude plugin validate solution` pass. Not finished: the end-condition part of acceptance criterion 3 (`--until merged:redesign` lifts the block) cannot pass until ISSUE-03 adds `--until` and its single-rule check. The hook point is in place, and the issue says that test lands with whichever issue merges second.
