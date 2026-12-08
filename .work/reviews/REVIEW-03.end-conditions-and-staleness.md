# REVIEW-03: End conditions and staleness (ISSUE-03)

- Branch: `feat/03-end-conditions`, range `95fe493..HEAD`. The ISSUE-03 work is in the first-parent commits `01fe1d6` … `39293d7`. The merge `f22fb0a` brought in `main`, including the remediated ISSUE-01.
- Read first: `.work/issues/ISSUE-03.end-conditions-and-staleness.md`, `.work/prds/PRD-01 - project-memory-plugin.md`, `.work/grills/project-memory-plugin.md` (Q5, Q6), `.work/research/harness-facts.md`, `docs/decisions.md` (D15).
- Review type: read-only and cold. I changed no code and no tests.
- Out of scope, as briefed: ISSUE-01 findings that are already fixed or listed in REVIEW-01, and the session-start length budget (ISSUE-09).

## Production-readiness verdict

**Not ready to merge.** The structure is sound:
- Conditions are parsed, validated and refused rather than redacted, as D15 requires.
- A hand-edited condition cannot reach git as an option.
- Ending a rule happens inside the ledger transaction, which re-renders under the lock.
- `end_if_met` is exported for enforcement.
- `retire` and `update` keep the old values in history.
- Every automated check passes.

Two behaviours break what the feature promises, and both reach Claude in a real session:

1. **A `merged:` rule ends before the branch is merged.** If you merge `main` into the feature branch while working on it, git's default subject is `Merge branch 'main' into redesign`. That subject counts as "redesign is merged", so the PRD's flagship rule ("leave checkout alone until the redesign is merged") lifts early. The branch name is also matched as a substring, so `redesign-v2` ends `merged:redesign` and `build-fix` ends `merged:ui` (I1).
2. **The staleness scanner reports ordinary, correct instructions as stale, at every session start.** On a realistic 14-line `CLAUDE.md`, all 15 of its findings were false positives. Examples: `application/json`, `react-dom/client`, `origin/main`, `pnpm uninstall`, a `# make sure …` comment. It also reports "Never run `npm install`" in a pnpm project as stale and suggests `Use pnpm install`. Claude is told to fix findings and the person accepts every change, so the plugin pushes Claude to break correct instructions, including the kind this plugin exists to keep (I2).

## Acceptance-criterion matrix

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Table tests per condition kind, met and unmet, against temporary git repos (merged with commits; just created at `HEAD`; deleted after merge; new vs. pre-existing tag; each version operator; past/future date; `exists`/`gone`; `commit` before/after baseline; manual; no git repo) | **Partial** | Every listed case is in `tests/test_until.py:82-226` and passes, driven through `nsit check`. But the implementation reports "met" in common unmet situations that no test covers: a `main`→branch merge, a substring branch name (I1), and a pre-existing tag that redaction rewrites (I3). |
| 2 | A `merged:redesign` rule is active, then ended by the next `UserPromptSubmit` after the merge; the hook output gives the evidence; the rendered files drop it; `nsit show` has the reason and history | **Satisfied** for the scenario as written | `tests/test_until.py:236-262`. Reproduced by hand: the output is `Rule r1 ended: until branch \`redesign\` is merged (…). It no longer applies.` |
| 3 | `retire` and `update` change the ledger, history and rendered files; an unknown id exits 2 | **Satisfied** | `features/lifecycle.py`; `tests/test_lifecycle.py` (retire and update, unknown and already-ended id → 2, nothing to change → 2, redaction, history in `show`). The UsageError is raised inside `ledger.transaction`, so nothing is written or rendered (`ledger.py:39-52`). |
| 4 | Scanner fixtures produce exactly the expected findings per check, with none on a clean fixture (no false positives for URLs, globs, built-ins or existing paths) | **Partial** | `tests/test_scanner.py` passes, and its clean fixture is clean. Outside the fixture, built-ins are reported (`pnpm uninstall`, `pnpm store`, `yarn workspace`, `bun run <file>`), and so are many tokens that are not paths (I2). |
| 5 | The same finding is not reported twice in one session, and is reported again in a new session if still true | **Satisfied** | `features/staleness.py:17-30`; the fingerprint leaves out the line number (`scanner.py:52-54`); `tests/test_staleness_report.py:24-41`. Reproduced: a second `session-start` with the same id adds nothing. |
| 6 | `scripts/test` passes on both Pythons | **Satisfied** | Second run: 139 tests OK on 3.9.6 and on 3.14.2, shellcheck clean, plugin validates. The first run had one error on 3.9 (see "Test, lint and manual evidence"). |

Required details outside the criteria, also checked:
- Rendered `Ends: <text>.` ✔ (`expiry.py:24-26`, `render.py:42-44`).
- `until.text` in words for every form ✔.
- Evaluation at `SessionStart` (order 5) and every `UserPromptSubmit` ✔.
- `ended: {at, reason}` and a history event ✔.
- Evidence is only the sha, tag, version or the condition's own value, never a commit subject ✔ (`conditions.py:7-8`).
- Scanner file set, skip list and depth 4 ✔.
- Output header, limit of 8 and `(N more: run nsit check)` ✔.
- PostToolUse triggers for `Write`/`Edit` of watched files and `mv `/`rm ` commands ✔.
- `nsit check` prints conditions and every finding ✔. It exits 0, except in M1.
- Approval: the branch adds only `guard.recorded_subcommand`, which *reads* a command already rewritten by the guard. `is_own_command` is unchanged, so this branch adds no way to approve a foreign command.

## Findings

### Critical

None.

### Important

#### I1. `merged:<branch>` ends early: the merge-subject fallback matches merges *into* the branch and substrings of other branch names
- **Where:** `solution/lib/nsit/conditions.py:130-135`.
- **Violates:**
  - ISSUE-03 "`merged:<branch>` … Met when …", whose intent is that the branch is merged.
  - PRD user stories 8, 9 and 29 ("a block with an end condition lifts when the condition is met", not before).
  - Design record Q5 and Q8 ("stops blocking the moment it is merged").
  - The branch's own test intent, `test_working_on_the_branch_itself_is_not_met` (`tests/test_until.py:120`). The guard `current != branch` at `conditions.py:119` protects path (a) but not path (b).
- **Failure scenarios** (all reproduced):
  ```sh
  N=$PWD/solution/bin/nsit; P=$(mktemp -d); cd "$P"; git init -q -b main
  git commit -q --allow-empty -m init; git checkout -q -b redesign; git commit -q --allow-empty -m s
  export NSIT_PROJECT_DIR="$P"
  $N remember 'Leave checkout alone' --why 'redesign in flight' --until 'merged:redesign'
  git checkout -q main; git commit -q --allow-empty -m hotfix; git checkout -q redesign
  git merge -q --no-edit main          # subject: "Merge branch 'main' into redesign"
  echo '{"session_id":"s1","prompt":"hi"}' | CLAUDE_PROJECT_DIR="$P" $N hook user-prompt-submit
  # -> "Rule r1 ended: until branch `redesign` is merged (merge commit 58b7eb3 names branch redesign)."
  ```
  - `git pull` on the branch has the same effect (`Merge branch 'redesign' of <url> into redesign`).
  - Substrings: `merged:redesign` is met when `redesign-v2` is merged, and `merged:ui` when `build-fix` is merged (`b-ui-ld`).
  - A non-merge commit whose subject is "merge the redesign notes" also counts.
- **Impact:** the rule leaves the rendered files and Claude is told "It no longer applies" while the branch is still in progress. With enforcement (ISSUE-04/05), a "never touch checkout until merged" block would lift early. Syncing `main` into a long-lived feature branch is the normal workflow for exactly the rules this condition is for.
- **Recommended correction:** keep (b) for what it is for, a deleted branch and PR merge commits:
  - Consider only real merge commits (`git log --merges`).
  - Match the branch name as a whole token: not preceded or followed by `[\w./-]`.
  - Ignore subjects where the branch is the merge target (`… into <branch>`, and `Merge branch '<branch>' of …`).
  - Skip (b) while `HEAD` is the branch itself, as (a) already does.

  Add table rows for each of these cases.
- **Blocks approval:** yes.

#### I2. The staleness scanner reports correct instructions as stale, and suggests edits that would break them
- **Where:**
  - `solution/lib/nsit/scanner.py:231-237`: path heuristic, any token containing `/`.
  - `scanner.py:33-36`: built-in list.
  - `scanner.py:251`: the `_PM_COMMAND` name stops at `/` and accepts any word.
  - `scanner.py:277-293`: other package manager, no regard for negation or `-g`.
  - `scanner.py:296` with `f.code()` at `scanner.py:80-87`: make in fenced comments and `VAR=value`.
- **Violates:**
  - ISSUE-03 acceptance criterion 4: "no false positives for … built-ins or existing paths".
  - PRD story 11 (be told when an instruction *no longer* matches the project).
  - Design record Q6, which promises findings Claude can act on. Every finding is injected into Claude's context at every session start (`features/staleness.py:53`), and the person accepts every change (harness facts).
- **Failure scenario** (reproduced: 15 findings, none real). A pnpm project with `package.json` scripts `build` and `dev`, a `Makefile` with `build`, an existing `src/app.ts`, and this `CLAUDE.md`:
  ```markdown
  - Use pnpm. Never run `npm install`: it breaks pnpm-lock.yaml.
  - Install pnpm once with `npm install -g pnpm`.
  - Remove a package with `pnpm uninstall lodash` or `pnpm remove lodash`.
  - APIs return `application/json`; branches are named `feature/<name>`, e.g. `feature/login`.
  - Import the client from `react-dom/client` and routing from `next/navigation`.
  - Our fork lives at `acme/widgets` and deploys from `origin/main`.
  - Go module: `github.com/acme/widgets`.
  - Run one file with `bun run scripts/seed.ts`; `pnpm store prune` frees disk.
  - `make DEBUG=1 build` builds with symbols.
  ```sh
  # make sure the db is running
  pnpm dev
  ```
  `nsit check` then reports:
  - `npm install` twice, with the advice `Use pnpm install`. The first is a rule *against* npm.
  - `pnpm uninstall` and `pnpm store`, both built-ins.
  - `application/json`, `feature/login`, `react-dom/client`, `next/navigation`, `acme/widgets`, `origin/main` and `github.com/acme/widgets`, all as "does not exist".
  - `bun run scripts` (the name was cut at `/`), reported twice.
  - `make DEBUG` and `make sure`.
- **Impact:**
  - Each new session gives Claude up to 8 of these findings as instructions to fix, and no human is in the loop.
  - If Claude acts on "Use `pnpm install`" for the line "Never run `npm install`", the instruction becomes "Never run `pnpm install`".
  - Even if Claude ignores them, the findings spend context every session and teach Claude to ignore the report, which hides the real findings.
  - The per-session fingerprints do not help, because each new session starts from an empty set.
- **Recommended correction** (deterministic, within the locked design):
  - **Paths:** report only when the first path segment exists (relative to the root or the file's folder) and the full path does not. This catches a moved or deleted file under a real folder, and drops MIME types, branches, `owner/repo`, import specifiers and module paths. Optionally also accept a missing token that has a file extension and starts with `./` or a known top-level folder.
  - **Package managers:**
    - Take the full npm/pnpm/yarn/bun command vocabulary as built-ins: `uninstall`, `un`, `config`, `cache`, `login`, `whoami`, `store`, `workspace(s)`, `dlx`, `set`, `help`, etc.
    - Skip `bun run <file-with-extension-or-slash>`.
    - Treat `bun test` / `bun build` as built-ins.
  - **Other package manager:** skip global installs (`-g`, `--global`) and lines that negate the command (`never`, `don't`, `do not`, `not`, `instead of`, `avoid`).
  - **make:** stop the name at `=` and skip `VAR=value` words. In fenced blocks, skip comment lines (`#`, `//`).
  - Add the fixture above, or one like it, to the clean-fixture test.
  - Record the narrowed heuristics in `docs/decisions.md`, because the issue text itself specifies the broad ones (see "Documentation conflicts").
- **Blocks approval:** yes. The user brief singles this out, and it fails acceptance criterion 4 for built-ins.

#### I3. A pre-existing tag that redaction rewrites ends a `tag:` rule at the next prompt
- **Where:** `solution/lib/nsit/conditions.py:105-106` stores `until["tags"]`. `persist.write_json` then redacts every string in the ledger, so a tag name containing a long random-looking segment is saved as `[redacted]`. `conditions.py:140` compares the live tag names against that list.
- **Violates:** the ISSUE-03 table: `tag:<glob>` is met by "a tag … that was not among the matching tags recorded at creation". Also D15 (values used for matching are validated, never redacted), here applied to data, not to the pattern.
- **Failure scenario** (reproduced):
  ```sh
  git tag release-9f8e7d6c5b4a39281706f5e4d3c2b1a0ffeeddcc
  nsit remember 'A' --why b --until 'tag:release-*'
  grep -A2 '"tags"' .claude/never-say-it-twice/memory.json   # -> "[redacted]"
  nsit check   # -> met (tag release-9f8e… was created)
  ```
- **Impact:** in repos whose tags carry a commit hash or build id (common in CI release tagging), the rule ends at the next prompt with wrong evidence.
- **Recommended correction:** store something redaction leaves alone, and compare on that. Options:
  - The count and a short hash of each matching tag, like the 16-character fingerprints in `scanner.py:52-54`.
  - The tag object's short sha.
  - The time the baseline was taken, then compare `git for-each-ref --format='%(creatordate:unix)' refs/tags/<glob>` against it.

  Add a test with such a tag.
- **Blocks approval:** no. It is narrow and easy to fix, but fix it with I1.

#### I4. A condition whose baseline commit is missing is silently never met
- **Where:** `solution/lib/nsit/conditions.py:110-112` and `:127`. `git log <base>..HEAD` and `git rev-list --count <base>..<tip>` fail when the baseline commit does not exist. `_git` returns None and the condition is "not met" forever.
- **Violates:** PRD story 8 (the rule ends by itself) and design record Q3/Q15 (the ledger is committed and reaches teammates).
- **Failure scenario** (reproduced):
  1. Record `--until merged:redesign` and `--until 'commit:ship it'` on top of a local commit.
  2. Amend that commit, then expire the reflog and gc. A teammate's clone of the pushed history is in the same state, and so is a shallow CI checkout.
  3. Merge `redesign` and commit `ship it`.
  4. `nsit check` prints `not met` for both, with no hint why.
- **Impact:** the rule never ends in that clone, and nothing tells anyone. `nsit check` hides the cause.
- **Recommended correction:**
  - If `rev-parse --verify -q <base>^{commit}` fails, fall back to the rule's `created` time (`git log --since=<created>`, `rev-list --count --since`).
  - In `nsit check`, say "baseline commit not found; measured from <date>".
  - Add a test that writes an unknown baseline into the ledger.
- **Blocks approval:** no.

### Minor

#### M1. One `exists:`/`gone:` path that `stat` cannot handle stops every rule from ending, and `nsit check` exits 1
- **Where:**
  - `solution/lib/nsit/conditions.py:214-215`: `Path.exists()` and `is_symlink()`.
  - `conditions.py:247-250` catches only `ValueError`, `AttributeError` and `TypeError`.
  - `features/expiry.py:62-63` evaluates every rule in one comprehension.
- **Violates:** ISSUE-03 "`nsit check` … Exit 0", and the spirit of D15 (one failing part never silences the others).
- **Failure scenario** (reproduced on Python 3.9, where pathlib ignores only ENOENT/ENOTDIR/EBADF/ELOOP):
  ```sh
  nsit remember A --why b --until "exists:$(python3 -c 'print("a"*300)')"
  nsit remember B --why b --until date:2000-01-01
  NSIT_PYTHON=/usr/bin/python3 nsit check          # exit 1: [Errno 63] File name too long
  echo '{"session_id":"s1","prompt":"hi"}' | NSIT_PYTHON=/usr/bin/python3 nsit hook user-prompt-submit
  # prints nothing; r2 (date in the past) is not ended; errors.log has the OSError on every prompt
  ```
  An `EACCES` folder on the path (`exists:private/x` with `private` set to mode 000) gives the same result.
- **Recommended correction:** add `OSError` to the handled exceptions in `check`, or wrap `_path` in `try/except OSError: return False`. Optionally refuse values longer than a path limit at parse time.
- **Blocks approval:** no.

#### M2. The folder-rule finding reports rules scoped to skipped folders, and suggests an option that does not exist yet
- **Where:** `solution/lib/nsit/scanner.py:191` (`all_files` walks with `SKIP_DIRS`) and `:386-389`.
- **Failure scenario** (reproduced by setting `scope.paths` in the ledger, because `--paths` arrives with ISSUE-02): a rule for `vendor/**` (for example "never edit vendored code") gets `rule r1 applies to \`vendor/**\`, which match no file` even though `vendor/lib/a.js` exists. The same happens for `dist/`, `build/` and `target/`. The suggestion `nsit update r1 --paths '<glob>'` fails today with `unrecognized arguments: --paths`.
- **Recommended correction:** for check 5, walk without `SKIP_DIRS`. Use a `MAX_WALK` cap and an early exit on the first match, rather than skipping folders a rule can legitimately target. Before ISSUE-02 lands, word the suggestion without `--paths`, or make ISSUE-02 own that wording.
- **Blocks approval:** no.

#### M3. Every git condition runs `git rev-parse --is-inside-work-tree` again for each rule, at every prompt
- **Where:** `solution/lib/nsit/conditions.py:245-246`, called once per rule from `features/expiry.py:62`.
- **Evidence:** 10 `merged:` rules make `user-prompt-submit` take 0.81 s wall-clock on this machine. That cost grows linearly, and it is added to every prompt (PRD story 33, harness facts: `UserPromptSubmit` blocks the prompt).
- **Recommended correction:** work out "in a repo" and `HEAD` once per evaluation and pass them in. Optionally skip git entirely when no active rule has a git condition, which the code already does through `with_conditions`.
- **Blocks approval:** no.

## Questions (not defects)

- **Q-a. What does "merged" mean?** Path (a) is met when the branch is an ancestor of the *current* `HEAD`. Suppose a branch `redesign-part2` was cut from `redesign` after the rule was made: checking it out ends the rule although nothing reached `main`. This follows the issue's wording. Is "merged into the current `HEAD`" the intended meaning, or "merged into the default branch"?
- **Q-b. Squash merges.** GitHub "Squash and merge" leaves neither an ancestor tip nor a subject containing "merge", so `merged:` never ends after a squash-merged PR. The issue does not cover this. Should the protocol steer Claude to `commit:<PR title>` or `tag:` for squash-merge repos?
- **Q-c. Pre-releases.** `version:>=1.2.3` is met by `1.2.3-beta.1`, because the suffix is dropped (`conditions.py:154-159`). This is acceptable if intended. SemVer orders `1.2.3-beta` before `1.2.3`.
- **Q-d. Whitespace in paths.** `parse` collapses runs of whitespace in every condition, so `exists:my  dir/x` checks `my dir/x`.

## Test, lint and manual evidence

- `scripts/test`:
  - First run: Python 3.9.6, 139 tests, **1 error**: `tests.test_guard.CommandGuardTest.test_answers_nothing_for_anything_else`, `FileNotFoundError` on the temporary project folder used as `cwd`. Python 3.14.2: 139 OK. shellcheck clean; plugin validates.
  - `/usr/bin/python3 -m unittest tests.test_guard`, three times: OK each time.
  - Second full run: OK on both Pythons.
  - I could not reproduce the error. The temporary folder disappeared during the test, which points to something outside the test (other worktrees were running suites at the same time) rather than to this branch. I am noting it, not reporting it as a defect.
- `shellcheck solution/bin/nsit`: no output.
- `claude plugin validate solution`: "✔ Validation passed".
- `git diff --check 95fe493..HEAD`: no output.
- Manual runs, against temporary git projects under `mktemp -d`, one with a space in its path:
  - I1: the three scenarios above.
  - I2: the 14-line fixture above, 15 findings.
  - I3: tag redaction.
  - I4: amend, gc, then merge.
  - M1: 300-character path on 3.9.
  - M2: `vendor/**` rule, plus `nsit update --paths`.
  - M3: timing.
  - Staleness reporting:
    - `session-start` twice in one session: reported once.
    - PostToolUse after `git mv`: nothing new to report, exit 0.
    - PostToolUse `Write` to a `package.json` outside the project: exit 0, no `errors.log`.
  - Every hook I ran exited 0 and printed one JSON object or nothing.
- Security: conditions that redaction would change are refused (`conditions.py:65-66`, test at `tests/test_until.py:65`). Ended reasons and history details are redacted (`expiry.py:49-53`). The update history is serialised and then redacted on write. I found no path for a secret to reach a written file in this range.
- Python 3.9: every new module has `from __future__ import annotations`. I found no `match` statement and no 3.10+ APIs. The `X | None` annotations are only annotations.

## Documentation conflicts and unresolved decisions

- **The issue text specifies the scanner heuristics that produce I2:** "contains `/`", and a closed built-in list. Narrowing them is a design change. Record it under D15 in `docs/decisions.md` (and in the issue) so ISSUE-08 scenarios and README text describe the narrowed check.
- **`merged:` path (b) is also specified literally** ("subject contains `merge` and the branch name"). The fix for I1 refines the wording. Record it the same way.
- **The folder-rule suggestion names `nsit update <id> --paths`**, which does not exist until ISSUE-02 (`scanner.py:388`). The issue's `nsit update [--paths …]` has the same dependency, while ISSUE-03 lists only ISSUE-01 under "Blocked by".
- **The session-start protocol text** (`features/expiry.py:91-92`) is left to ISSUE-09, as briefed.

## Recommended remediation order

1. **I1:** make `merged:` path (b) strict (merges only, whole-token name, not the target, not on the branch). Add table rows.
2. **I2:** narrow the path, built-in, package-manager and make heuristics. Add a realistic clean fixture. Record the decision.
3. **I3:** store a tag baseline that redaction cannot rewrite.
4. **M1:** catch `OSError` in condition checks, so one rule cannot stop the others.
5. **I4:** fall back to the creation time when the baseline commit is missing, and say so in `nsit check`.
6. **M2**, then **M3**.

## Final verdict

**Changes required.** I1 and I2 block approval. I3, I4 and M1–M3 can follow in the same remediation pass.
