# ISSUE-09: integration tests, one protocol, decision log

## Their words

Implement ISSUE-09 on this branch (`feat/09-integration`, cut from `main` after every feature landed): `.work/issues/ISSUE-09.integration-and-protocol.md`. Part 1 of the issue (merging the branches) is already done on `main`; do parts 2 to 4.

Read first: the issue, `.work/prds/PRD-01 - project-memory-plugin.md`, `docs/decisions.md`, and the code (`solution/lib/nsit/`, especially `features/`, `registry.py`, `protocol.py` and every session-start handler that adds a paragraph).

1. Cross-feature behaviour tests through `nsit hook` and the CLI, against temporary git projects (fix the code where a test shows a real defect, test first): end condition + block lifts (`--block-paths 'src/checkout/**' --until merged:redesign`); scope + enforcement on the same folder (block message wins); lesson + block (`nsit learn … --block-command '<failing command>'` denies it with the lesson); `PreToolUse` merging (one deny with all reasons joined, no approval, when any feature denies a non-`nsit` command); duplicate/related checks apply to `learn` as well as `remember`; a Stop gate never fires twice for the same thing; a rule ended by its condition is neither surfaced, nor enforced, nor rendered.
2. One protocol: replace the per-feature session-start paragraphs with a single text in one place (≤ 1,800 characters, facts and usage, not system commands), covering exactly what the issue lists. Notices (ended rules, stale instructions, repeated failures, size cap) stay as separate short handlers. Add a test that parses every `--option` and subcommand the protocol names and fails if `nsit help` does not list it, and a test for the length limit.
3. `docs/decisions.md`: make it match the code (handler isolation, absolute binary path in approvals, folder surface heading, rendered sentence order, patterns validated not redacted, strict `merged:` matching, baseline fallback, narrowed scanner, `--failed` for `learn`, the 30-rule cap). Keep it at most 150 lines; merge, don't append duplicates.
4. A defect seen in a real end-to-end run: Claude recorded a folder rule with `nsit remember … --paths 'src/api/**'` and, in the same session, its first `Edit` under `src/api/` was denied by the surface-once gate with that very rule. A rule recorded (or updated, or learned) in a session must count as already surfaced in that session for every trigger (folder, command, prompt). Behaviour test first, then the fix.
5. Two gaps seen in real end-to-end runs (behaviour tests first):
   a. Relatedness misses fail-then-fix pairs that differ only in runner words, flags or environment: `node --test` failing then `TZ=UTC node --test` working, and `npm test` failing then `npm run test:ci` working, must be related. Rule: when either command has no significant token left, compare the normalised commands with leading environment assignments removed (flags kept); and a package script `name:variant` is related to `name`. Add both to the relatedness table.
   b. A "never" rule recorded without enforcement stays a polite reminder. When `remember`/`learn` stores a rule whose text forbids a command (it starts with or contains `never`, `don't`, `do not`, `stop`, `no more` followed by `run`/`use`/a back-ticked command) and no `--block-*`/`--detect-command` was given, print one extra line: `To enforce it, run: nsit update rN --block-command '<suggested regex>'` with a conservative regex for the named command (e.g. `\bgit\s+push\b`), or without a suggestion when no command can be named. Never block on its own.
6. `./check` must not FAIL "no secrets": today it flags `tests/test_enforce.py` and `.work/reviews/REVIEW-04.enforcement.md` for secret-shaped sample literals. Build test secrets from parts at runtime (as the other tests do) and reword the review's sample (describe it instead of quoting it). Search the whole repository for any other match of `./check`'s secret regex and fix it the same way. Never weaken `./check`.
7. Run the whole suite with `TMPDIR=$(mktemp -d) scripts/test` (check its own exit status before each commit), `shellcheck solution/bin/nsit`, `claude plugin validate solution` and `claude plugin validate .`.

Small coherent commits `type(scope): Sentence-case description`, never commit failing tests, do not push. Final report: acceptance criteria with evidence, defects found by the cross-feature tests and their fixes, commits, tests run. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for ISSUE-09`.

## What I did

- I read the issue, the PRD, the decision log and the code, and ran the suite first (386 tests green on both Pythons).
- I wrote cross-feature tests (`tests/test_integration.py`). They showed that a rule whose end condition was met mid-turn still blocked or was surfaced, because enforcement's end-condition hook was a stub and the surface gates and the lesson stop never checked conditions. I added `expiry.unended`, which re-checks a rule just before it acts, ends it and tells Claude. Scope plus block, lesson plus block, PreToolUse merging, clean checks on learn and the Stop gate already worked; the tests now pin them.
- I fixed the item-4 defect, tests first (`tests/test_recorded_surfaced.py`). A rule that remember or learn added or confirmed, or that update changed, is now marked surfaced in the session.
- I extended relatedness (table rows plus a hook test) and added the "To enforce it" line for "never" rules (`tests/test_enforce_suggestion.py`).
- I replaced the protocol paragraph and the scope paragraph with one protocol (1,635 characters), with tests for the length, the coverage, and every option and subcommand it names being in `nsit help`.
- I removed the secret-shaped token literal from `tests/test_enforce.py` and the REVIEW-04 sample. No other file matches `./check`'s regex, and `./check` itself is unchanged.
- I rewrote `docs/decisions.md` (103 lines), merging the review decisions into their entries.
- I ran `scripts/test` before every commit (exit 0, 412 tests on both Pythons at the end), `shellcheck`, and `claude plugin validate` on `solution` and `.`. All passed, with warnings only (no icon, no marketplace description).

## Files changed

- solution/lib/nsit/features/expiry.py, enforce.py, surface.py, failures.py, remember.py, lifecycle.py, protocol.py, scope.py
- solution/lib/nsit/related.py
- tests/test_integration.py, tests/test_recorded_surfaced.py, tests/test_enforce_suggestion.py, tests/test_relatedness.py, tests/test_session_start.py, tests/test_until.py, tests/test_enforce.py
- docs/decisions.md
- .work/reviews/REVIEW-04.enforcement.md

## Where it stands

Done for items 1 to 7, in seven commits, not pushed. `./check` still FAILs "README.md: still the challenge brief"; replacing the README belongs to ISSUE-08. Open risk, written in the decision log: a scoped rule whose surface-once deny is dropped because a block wins on the same call counts as surfaced without being shown.
