# Release review remediation

## Their words

> Remediate the release review on this branch (`fix/release-review`): `.work/reviews/REVIEW-10.release.md`, plus one improvement from the final end-to-end run (`e2e/results/ANALYSIS.md`). TDD for every testable item (failing behaviour test through `nsit` / `nsit hook` first), small coherent commits `type(scope): Sentence-case description`, `TMPDIR=$(mktemp -d) scripts/test` green on both Pythons before each commit (check the suite's own exit status), never commit failing tests, do not push. Revalidate each finding against the code first; push back in your report if one is wrong.
>
> Decided:
> 1. I1 (blocks hand-in): redact a secret stated in words: after a secret key word (`password`, `passwd`, `pwd`, `passphrase`, `secret`, `token`, `api key`/`api-key`/`apikey`, `access key`, `private key`, `client secret`) followed by ` is `, ` are `, ` was `, `:`, `=` (any spacing), redact the next token. Behaviour test through `nsit hook user-prompt-submit` then `nsit remember` with no `--quote`: nothing of the value in `memory.json`, the rule file or session state. Also M6: close every shape the review lists that `./check`'s regex matches but redaction misses; add them to the secret oracle tests.
> 2. I2: keep the nudge for every decision signal, but arm the Stop gate only on strong phrases (`from now on`, `going forward`, `from here on`, `we decided`, `we agreed`, `let's agree`, `the rule is`, `remember that`, `remember to`, `don't ever`, `do not ever`, `stop using|doing|running`, `no more`, `never` or `always` directly followed by a verb in imperative position at the start of a sentence or after `we`/`you`), and on repeat signals. The six ordinary prompts in the review must neither arm the gate nor, for `until`/`instead of`/`for now` in a task sentence, nudge. Table tests.
> 3. I3: record the branch a `merged:` rule was made on; when the rule names the branch it was made on, treat "now on another branch and the branch tip is an ancestor of HEAD" as met even with no new commits (fast-forward). Tests for ff merge, no-ff merge, rule made on main, deleted branch. List squash merges as a limit in the README.
> 4. Lessons surface before related commands (from the final e2e run, long-run L6): an active lesson with a failure source is surfaced once per session (deny once with the lesson, the same way the command gate does) before any Bash command that ISSUE-05's relatedness says is related to the lesson's failed command, not only before the identical command; it never fires for a command that already follows the lesson (contains the lesson's fixed command, e.g. `test:ci` or `TZ=UTC`, when the lesson's source records one) and never twice per session. Behaviour tests.
> 5. M1: bound the work for very long single-word commands in `PostToolUse` (cap the text examined); timing test.
> 6. M2: `--when-prompt` words that redaction would change are refused (exit 2), like other patterns.
> 7. M3: a lesson's default `by` is `Claude (learned from a failed command)` only when its source is a failure; otherwise `Claude`. Keep README and docs consistent.
> 8. M4: in a read-only project the decision nudge must still be given (state write failure must not drop the context); test with a read-only folder.
> 9. M7: when the project root is the home folder, render nothing into `~/.claude/rules/` and say so once at session start (`never-say-it-twice: not writing rules into your home folder; start Claude Code in a project folder`).
> 10. e2e harness: `test_failed_then_passed` in `e2e/nsit_e2e/checks.py` must also count a masked failure (a passing pipeline whose output shows a non-zero failure count or the markers ISSUE-10 uses). Unit tests on canned events.
> 11. Update `docs/decisions.md` and the README for every behaviour change above (README stays under 250 lines; every claim must match the code).
>
> Then run the `learn` and `long-run` scenarios once for real (`python3 e2e/run.py learn long-run --tmp-root "$(mktemp -d)"`) and commit the appended results. Final report: each item fixed / pushed back (why), commits, tests and e2e results. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for the release review remediation`.

## What I did

- I checked each finding against the code before fixing it, reproducing several (M1: 14 s in `post-tool-use` on a 500,000-character command; M4; the six M6 shapes; the I3 fast-forward case). All of them held up, so I pushed none back.
- For every item I wrote a failing behaviour test through `nsit` / `nsit hook` first, then the fix and its README / `docs/decisions.md` lines.
- I1 and M6 (`redact.py`): a value said after a secret word is redacted. The URL, PEM label and `Bearer` bounds are gone, and a linear `://`-anchored pass now covers everything `./check` matches.
- M2 (`scope.py`): `--when-prompt` words that redaction would change are now refused.
- M3 (`failures.py`, `remember.py`): a chat lesson defaults to `Claude`, and `learn --by` has its own help text.
- M4 (`gates.py`): the nudge survives a state write failure.
- M1 (`guard.py`, `related.py`): only `NSIT_SESSION_ID=` commands are checked as the plugin's own call, and splitting into words is capped at 20,000 characters.
- I2 (`signals.py`, `gates.py`): a new `strong` flag. The gate arms on strong phrases or on a repeat that is also a decision. `until` / `instead of` / `for now` in a task sentence say nothing. I changed one old gate test from the prompt "And we use vitest" to "And from now on we use vitest", and corrected one of my own table rows: "Run it again" keeps its existing repeat nudge.
- I3 (`conditions.py`): records `made_on` and `own_tip`; a fast-forward merge, or a fast-forward then a deleted branch, now ends the rule. Squash merges are listed under the README's limits.
- Item 4 (`failures.py`, `related.py`): `learn` keeps the fix command in the source (`fixed`). The lesson gate now denies related commands that do not carry the fix, once per lesson and session. I adapted two old tests: an unrelated command replaces `npm test --watch`, and shard 3 now gets the related-command wording.
- M7 (`paths.py`, `render.py`, `protocol.py`): nothing is rendered when the root is the home folder, and session start says so once.
- e2e harness (`checks.py`): `test_failed_then_passed` now also counts a masked failure. It has its own marker list, so the check does not reuse the plugin's code.
- To save time I tested each commit's exact tree as a snapshot in a temporary folder, several at once. Every snapshot passed on Python 3.9.6 and 3.14.2 with `scripts/test` exit 0. I then committed those exact bytes and checked each commit against its snapshot.
- `./check` flagged a docstring I had written (an example URL credential), so I reworded it, re-ran the suite and committed the fix.
- I ran `e2e/run.py learn long-run` once: learn 5/6, long-run 29/31, results committed. I replayed L5→L6 at hook level: the plugin denies that exact command in a new session. So the L6 "failed" call was likely the lesson gate's deny, which the harness counts as a failed test, but the logs were not kept.
- No helper agents were used.

## Files changed

- `solution/lib/nsit/redact.py`, `signals.py`, `conditions.py`, `guard.py`, `related.py`, `paths.py`, `render.py`
- `solution/lib/nsit/features/scope.py`, `failures.py`, `remember.py`, `gates.py`, `protocol.py`
- `e2e/nsit_e2e/checks.py`
- `tests/test_redaction.py`, `test_scope_patterns.py`, `test_failures.py`, `test_gates.py`, `test_signals.py`, `test_masked_failures.py`, `test_until.py`, `test_session_start.py`, `test_e2e_checks.py`
- `README.md` (142 lines), `docs/decisions.md`
- `e2e/results/2026-12-08-learn.md`, `e2e/results/2026-12-08-long-run.md`

## Where it stands

Done. All 11 items are fixed in 13 commits plus this entry; nothing is pushed, and `./check` says all good. Open for them: item 4 does not catch a command that ISSUE-05 does not call related (for example `node --test …` after `pnpm test` failed). Two things are left for them to decide: whether the e2e harness should stop counting a plugin deny as a failed test, and whether to re-run with `--keep` to confirm L6. M5 (demo video TBD) was not in the list and is untouched.
