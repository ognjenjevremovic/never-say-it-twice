# ISSUE-05: remediation after REVIEW-05

**Their words:**

> The independent review of ISSUE-05 is in: `.work/reviews/REVIEW-05.learn-from-failures.md`. Verdict: changes required. First merge `main` into this branch (merge commit, no rebase) and keep `scripts/test` green. Then remediate with TDD (failing behaviour test first), small coherent commits, `scripts/test` green on both Pythons before each commit. Revalidate each finding against the code first; push back in your report if one is wrong.
> - I1: no secret-shaped literal in any test file (build test secrets from parts at runtime, as the other tests do); `./check`'s "no secrets" must pass on this branch's files.
> - I2: the repeated-failure notice stops as soon as a lesson covers the command, including a lesson recorded in the same session that showed the notice.
> - I3: shell operators, redirections and pipeline tails are never "significant tokens"; only the first simple command of each side is compared (split on `&&`, `||`, `;`, `|`, and drop redirections). Add the review's cases to the relatedness table.
> - I4 (decided): `nsit learn` attaches the lesson to the pending lesson or failure whose command shares the most significant tokens with the lesson's text and why; when none shares any, it uses the newest only if exactly one item is pending, else the source is `chat` and no recurrence deny is armed. An optional `--failed '<command>'` lets Claude name it explicitly (validated, redacted). Test both.
> - M1: compare full normalised commands (store a hash of the full normalised command alongside the capped display text).
> - M2: a failing chained command that starts with an `nsit` call but goes on to run something else is still kept (only the plugin's own approved commands are skipped; use the guard's check).
> - M3: document the `pending_failures` / `pending_lessons` shapes in a short docstring at the public accessor ISSUE-07 will use, and expose that accessor.
> - M4: remove the duplicated `_sentence` (one shared helper).
>
> Final report: each finding fixed / pushed back (why), commits, tests with results. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for ISSUE-05 remediation`.

**What I did:**

- I merged `main` into the branch with a merge commit; there were no conflicts.
- Some suite runs failed in ways that came from outside these tests: a temp project vanished mid-test, and one run was killed with SIGTERM. Other sessions on this machine were running their suites at the same time. With a private `TMPDIR` the suite passed; I used one for every later run.
- I checked each finding against the code before changing anything. All eight held, so I pushed back on none.
- I fixed each finding test-first, one commit each:
  - I1: the test's credentials URL is now built from parts, and I reworded the one line in REVIEW-05 that quoted the same literal.
  - I3: commands are compared by their first simple command that does project work, and the review's cases are in the table.
  - M2: only the plugin's own commands, as the guard approves or rewrites them, are skipped. I added `guard.rewritten_subcommand` for that.
  - I4 and I2: `learn` matches the lesson's words, the new `--failed` option names the command, and the session-start notice names `--failed` and records which failures it showed.
  - M1: commands are matched by a key, a hash of the whole redacted command.
  - M4: one shared `render.sentence`.
  - M3: public `pending_failures`, `pending_lessons` and `clear_pending_lessons`, with the shapes in the module docstring.
- I worked alone, with no helper agents. I re-ran the I2 flow with real commands in a scratch project and then deleted it.

**Files changed:**

- `solution/lib/nsit/features/failures.py`
- `solution/lib/nsit/related.py`
- `solution/lib/nsit/guard.py`
- `solution/lib/nsit/render.py`
- `tests/test_failures.py`
- `tests/test_relatedness.py`
- `.work/reviews/REVIEW-05.learn-from-failures.md` (one line)
- The merge brought in `main`'s changes.

**Where it stands:** Done. `scripts/test` passes on Python 3.9.6 and 3.14.2 (128 tests) with a private `TMPDIR`. `./check` passes "no secrets"; its only FAIL is the README still being the challenge brief, which is expected. Nothing is pushed.
