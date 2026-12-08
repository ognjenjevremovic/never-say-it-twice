# REVIEW-06: Keep the instructions clean

- **Issue:** `.work/issues/ISSUE-06.clean-instructions.md` (PRD-01 user stories 22–26, design record Q11, decision D11)
- **Branch:** `feat/06-clean`
- **Range reviewed:** `dcd2e13d6f120d410609f5723b5deef2cc0ddeff..HEAD` (`c778e8a`). Only the ISSUE-06 changes count; what came in through merges was not reviewed.
- **Reviewer:** written cold. I did not write this code. Read-only: no code or tests were changed.
- **Files reviewed:** `solution/lib/nsit/similarity.py`, `solution/lib/nsit/features/clean.py`, and the changes to `features/remember.py`, `features/lifecycle.py`, `registry.py`, `persist.py` and `cli.py`; `tests/test_clean.py`, `tests/test_similarity.py`, and the `--force-new` additions to `tests/test_redaction.py`, `tests/test_until.py` and `tests/test_scope_patterns.py`.

## Production-readiness verdict

**Not ready to merge.** The code is well built: duplicates confirm, `--replaces` links both ways, `--replaces-line` keeps the rest of the file byte-identical and keeps its mode, invalid targets change nothing, symbolic links are refused, the scanner check is fast, and the suite passes on both Pythons. Three problems with how the similarity scores are used undo the issue's goal, though:

1. **A reversed rule counts as a duplicate.** The plugin answers "confirmed again" and keeps the old rule (C1).
2. **An ordinary "Use X, not Y" rule is refused** because of unrelated rules and lines it shares only `use` and `not` with. The refusal then tells Claude to delete the unrelated line (I1).
3. **`--replaces-line` can delete a different line from the one the refusal named** when the file holds a Unicode line separator or a form feed (I2).

## Acceptance-criterion matrix

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Similarity table tests (≥ 15 pairs), with "Use npm" / "Use pnpm, not npm" related, a reworded duplicate, and unrelated rules about tests and styling | **Satisfied**, but the table has a gap | `tests/test_similarity.py:16-39` has 22 pairs, all checked in both directions. It has no pair that differs only in polarity ("X" / "Do not X"), and that is where C1 hides. |
| 2 | Recording the same rule twice keeps one rule with a `confirmed` event; one rendered line | **Satisfied** | `tests/test_clean.py:22-36`. I also reproduced it by hand. |
| 3 | A related rule exits 3 and stores nothing; `--replaces r1` replaces and links, and only the new rule is rendered; `--force-new` keeps both | **Satisfied** | `tests/test_clean.py:52-82`. Unknown, inactive and self ids exit 2: `:90-108`. |
| 4 | "Use yarn for everything" in `CLAUDE.md` + "Use pnpm, not yarn" exits 3 naming `CLAUDE.md:<n>`; `--replaces-line` removes that line, the rest stays byte-identical, and the history holds the old text | **Satisfied for the fixture; partial in general** | `tests/test_clean.py:126-135, 160-178`. With U+2028, U+0085, `\f`, `\v` or `\x1c-\x1e` in the file, the line number in the refusal and the line `--replaces-line` removes differ (I2). |
| 5 | An invalid `--replaces-line` (other file, bad line, path outside the project) exits 2 and changes nothing | **Partial** | `tests/test_clean.py:197-213` covers ten cases. `CLAUDE.md:²` exits **1** with `nsit: invalid literal for int()` (M1). |
| 6 | The cross-file duplicate finding appears for a fixture and not for a clean one | **Satisfied** | `tests/test_clean.py:233-265`, plus the session-start hook path. |
| 7 | `scripts/test` passes on both Pythons | **Satisfied** | 265 tests OK on 3.9.6 and 3.14.2 (see the evidence section). |
| – | Required detail: duplicate → `confirmed` (by, at, quote) | Satisfied | `clean.py:66-69`. |
| – | Required detail: size notice past 30 always-on rules | Satisfied | `clean.py:268-274`; `tests/test_clean.py:268-298`. |
| – | Required detail: `learn` goes through the same flow (focus) | **Satisfied** (checked on a trial merge with ISSUE-05) | See the evidence section: `learn` refuses related rules and lines, confirms duplicates, and takes `--replaces` and `--replaces-line`. ISSUE-05's tests pass on the merged tree. |

## Findings

### Critical

#### C1. A rule that reverses an existing rule is "confirmed" as that rule; the reversal is lost

- **Where:** `solution/lib/nsit/similarity.py:14-19` (stop words) and `:58-62` (`duplicate`), used at `solution/lib/nsit/features/clean.py:197-203`.
- **Violated:** PRD story 23 ("a rule that changes an earlier one … replace it … never a contradiction"); design record Q11 ("A related rule is refused until Claude says `--replaces`"); issue flow step 1 is meant for a *near-duplicate*, not for its opposite.
- **Failure scenario:**
  ```sh
  nsit remember 'Mock the database in unit tests' --why speed                     # Kept r1
  nsit remember 'Do not mock the database in unit tests' --why 'mocks hid a bug'  # "Already kept as r1; confirmed again." exit 0
  nsit remember 'Always rebase feature branches on main before merging' --why x  # Kept r2
  nsit remember 'Never rebase feature branches on main before merging' --why y   # "Already kept as r2; confirmed again." exit 0
  ```
  `nsit list` still shows "Mock the database…" and "Always rebase…". Why it happens: `always` and `do` are stop words. `not` or `never` is then the only token that differs, and with four or more other tokens the Jaccard is ≥ 0.8 (4/5, 5/6).
- **Impact:** this is the worst outcome for the feature. The person reverses a decision, Claude is told the reversal was kept, and the rendered files keep telling every later session, and every teammate, the opposite. Nothing is refused, so Claude has no reason to look again.
- **Fix:** count polarity. Treat two texts as duplicates only when they have the same negation markers (`not`, `no`, `never`, `dont`/`don't`, `avoid`, `without`, `stop`; `always` and `never` as opposites). Otherwise they are related, which exits 3 and points Claude at `--replaces`. Take `always` out of the stop words, or make it a polarity marker. Add table pairs: "X" / "Do not X", "Always X" / "Never X", "Use X" / "Never use X" (each related and never duplicate), plus one CLI test showing that the reversal exits 3.
- **Blocks approval:** yes.

### Important

#### I1. "Use X, not Y" rules are refused because of unrelated rules and lines; the refusal invites deleting an unrelated human line

- **Where:** `solution/lib/nsit/similarity.py:81` (`len(shared) >= 2 and overlap >= 0.5`), with stop words at `:14-19` that keep `use`, `not`, `never`, `no`, `run` and `only`; also the bare `rest` member at `:30`. Used at `clean.py:207` (rules) and `clean.py:53-58` (lines).
- **Violated:** issue flow steps 3 and 4 refuse *related* rules and lines. Review focus: no false refusals on ordinary rules. PRD Problem Statement: a contradictory `CLAUDE.md` must not get worse, and here the plugin offers to delete a line that has nothing to do with the rule.
- **Failure scenario** (fresh project):
  ```sh
  nsit remember 'Use pnpm, not npm' --why lockfile    # Kept r1
  nsit remember 'Use ruff, not flake8' --why faster   # exit 3: "touches what these active rules say: … [r1]"
  nsit remember 'Never commit to main' --why x        # Kept r2
  nsit remember 'Never commit secrets' --why y        # exit 3, related to r2
  ```
  Against a real instruction file (this repo's `CLAUDE.md` copied into a temp project), "Use pnpm, not npm", "Use unittest, not pytest" and "Use ruff, not flake8" each exit 3 naming `CLAUDE.md:32: - Do not try the plugin in this repo; use ./try-plugin on another project.` The only shared tokens are `use` and `not`, and a four-token rule needs only two shared tokens to reach 0.5. In my sample of 19 everyday rules, 6 were refused; at least 3 of those had no real link to the line. Also, `similarity.related('Keep the rest of the config unchanged', 'Keep the API on GraphQL')` is `True`, because `rest` counts as a family member without any API context.
- **Impact:**
  - Every "Use X, not Y" rule after the first costs Claude a retry. That is the most common shape a correction takes, and the shape the PRD itself uses.
  - The refusal text says "If the new rule outdates a line, run again with --replaces-line CLAUDE.md:32". If Claude misjudges once, the plugin deletes an unrelated, correct line from a file the person wrote, with no permission prompt (the approval hook runs it).
- **Fix:**
  - When counting the two shared tokens for the overlap rule, ignore generic and polarity words (`use`, `not`, `no`, `never`, `dont`, `run`, `only`, `prefer`, `avoid`, `keep`, …). Keep those words in the token sets, so C1's polarity check and `duplicate` still see them.
  - Give the `rest` member the same kind of context gate as `quotes` (`api`).
  - Add table pairs "Use pnpm, not npm" / "Use ruff, not flake8" (neither) and "Never commit to main" / "Never commit secrets" (neither), and keep "Use npm" / "Use pnpm, not npm" related through the family rule.
- **Blocks approval:** yes. This is the specific risk the review was asked to check, and it can delete a person's line.

#### I2. `--replaces-line` can remove a different line from the one the refusal named

- **Where:** line numbers in the refusal come from `scanner._read` → `str.splitlines()` (`solution/lib/nsit/scanner.py:117`, used through `clean.statements`, `clean.py:30-43`). The removal counts lines with `bytes.splitlines()` (`clean.py:138`). `str.splitlines` also breaks at U+2028, U+2029, U+0085, `\v`, `\f` and `\x1c-\x1e`; `bytes.splitlines` breaks only at `\n`, `\r\n` and `\r`.
- **Violated:** issue step 5 ("That one line is removed"). Review focus: `--replaces-line` must change exactly one line of a human file and nothing else.
- **Failure scenario** (`/tmp/rev06/probe1.sh`; the project path holds a space):
  ```sh
  printf '# P\n\nIntro text\xe2\x80\xa8more intro.\nKeep pull requests small.\nUse yarn for everything.\nDeploy on Fridays only.\n' > CLAUDE.md
  nsit remember 'Use pnpm, not yarn' --why x                                # exit 3: "CLAUDE.md:6: Use yarn for everything."
  nsit remember 'Use pnpm, not yarn' --why x --replaces-line 'CLAUDE.md:6'  # "Removed CLAUDE.md:6 …: Deploy on Fridays only."
  ```
  The file still says "Use yarn for everything." and has lost "Deploy on Fridays only." A form feed (`printf 'Intro.\fPage two.\nUse yarn…'`) shifts the numbers the same way. U+2028 often comes along when text is pasted from a web page or a document.
- **Impact:** a correct line the person wrote is deleted, and the contradiction the command meant to remove stays. Its text does go into the rule's history, and the output names it, but nothing stops the write.
- **Fix:**
  - Number lines the same way in both places: either `clean.statements` / `related_lines` read the file with the same byte split as `_line_targets`, or `scanner._read` splits only on `\r\n|\r|\n` (that also corrects the scanner's other line numbers).
  - Also check, before writing, that the target line is an instruction line related to the new rule (see M2). That catches any leftover drift, including a person editing the file between the refusal and the retry.
  - Add a CLI test with U+2028 and with `\f` in `CLAUDE.md`.
- **Blocks approval:** yes.

#### I3. A duplicate silently drops the new call's `--until` (and its reason)

- **Where:** `solution/lib/nsit/features/clean.py:62-64` (`_scope_key` compares only paths, commands and prompts) and `:197-203`.
- **Violated:** PRD Problem Statement ("A temporary instruction … either vanishes or turns into a permanent order"), user story 8, design record Q5. CLAUDE.md conventions on honest output: Claude is told the call succeeded.
- **Failure scenario:**
  ```sh
  nsit remember 'Leave the checkout folder alone' --why redesign                                          # Kept r1
  nsit remember 'Leave the checkout folder alone' --why 'redesign in progress' --until 'merged:redesign'  # "Already kept as r1; confirmed again."
  ```
  The ledger still has `r1.until == None`. The `confirmed` detail is `confirmed by Tester`: the new reason and the end condition are both gone. Once ISSUE-04 merges, `--block-command`, `--block-paths` and `--detect-command` on a duplicate are lost the same way.
- **Impact:** the person adds an end condition, Claude believes it was kept, and the rule stays a permanent order. That is exactly the failure the PRD names first.
- **Fix:** count a text duplicate as a confirmation only when the new call adds nothing: same scope, same `until`, same enforcement. Otherwise treat it as related (exit 3, suggest `nsit update rN --until …` or `--replaces rN`). Or apply the new `until` and enforcement to the existing rule and say so in the output. Also record a `why` that differs from the kept one in the `confirmed` detail.
- **Blocks approval:** yes. It is a small change, and without it the duplicate path loses what the person said.

### Minor

#### M1. A non-decimal digit in `--replaces-line` crashes with exit 1 instead of exit 2

- **Where:** `clean.py:121` (`number.isdigit()`, then `int(number)`).
- **Violated:** issue step 5 ("Anything invalid exits 2"); PRD exit codes.
- **Failure scenario:** `nsit remember 'Write docs' --why x --replaces-line 'CLAUDE.md:²'` prints `nsit: invalid literal for int() with base 10: '²'`, exit 1. `'²'.isdigit()` is `True`, but `int('²')` fails. Nothing is written, because the error comes before any change.
- **Fix:** use `number.isdecimal()` and `number.isascii()`, or `int()` inside `try`/`except ValueError` → `_line_error`.
- **Blocks:** no.

#### M2. `--replaces-line` accepts lines that are not instruction lines (front matter, code fences, blank lines, headings)

- **Where:** `clean.py:134-145` checks only that the line number is in range.
- **Violated:** PRD Out of Scope ("Editing human instruction files beyond removing the one line named"). The issue's intent is "removes an outdated hand-written line".
- **Failure scenario:**
  ```sh
  printf -- '---\npaths: api/**\n---\nUse jest for api tests.\n' > .claude/rules/api.md
  nsit remember 'Run api tests with vitest, not jest' --why x --replaces-line '.claude/rules/api.md:2'
  ```
  This exits 0 and removes `paths: api/**`. The person's folder-scoped rule now loads in every session. In the same way, `CLAUDE.local.md:3` that points at a ```` ``` ```` fence is removed, which unbalances the fence.
- **Impact:** Claude has to give a wrong line number first. The plugin then accepts a change that alters what the person's file means, not only one stale instruction.
- **Fix:** accept only line numbers that `statements(f)` returns, and refuse with exit 2 otherwise ("line N is not an instruction line"). Optionally also require `similarity.related(line, rule)`, which also covers I2's drift.
- **Blocks:** no.

#### M3. On a confirmed duplicate, the redaction notice is not printed

- **Where:** `solution/lib/nsit/features/remember.py:81-83` returns before the `if redacted:` message.
- **Violated:** PRD story 5 ("told what was kept"); the notice that `remember` prints everywhere else.
- **Failure scenario:** keep "Use the staging database for tests", then `nsit remember 'Use the staging database for tests' --why x --quote 'password=hunter2 is the staging one'`. The quote is redacted into the `confirmed` detail, but the output is only "Already kept as r1; confirmed again."
- **Fix:** print the redaction line on both paths.
- **Blocks:** no.

## Questions (not counted as defects)

1. **A rule that repeats a human line word for word is refused (exit 3).** `AGENTS.md` says "Run the linter before every commit." and `nsit remember 'Run the linter before every commit'` gets the generic "outdates a line" advice. The issue's step 4 says to refuse, so this follows the spec. A dedicated message ("already in AGENTS.md:1; nothing to keep, or `--replaces-line` to move it into memory") would save Claude from guessing. Should duplicates of human lines get their own answer?
2. **`--replaces rN` skips the related check against every other rule** (`clean.py:205`). The issue's step 3 reads that way, but "Use pnpm" `--replaces r1` can still leave r5 "Use yarn for scripts" active beside it. Is that intended?
3. `clean.py` reaches into `scanner._printable`, `scanner._rule_location` and `InstructionFile._walk`. That is not a defect, but these private helpers are now shared API between ISSUE-03 and ISSUE-06, so a rename on either side breaks the other without a test failing in the right place.

## Test, lint and manual evidence

| Command | Result |
|---|---|
| `TMPDIR=$(mktemp -d) scripts/test` | Python 3.9.6: 265 tests OK (157.8 s); Python 3.14.2: 265 tests OK (81.5 s); shellcheck and validate steps clean; `exit 0` |
| `shellcheck solution/bin/nsit` | clean (exit 0) |
| `claude plugin validate solution` | `✔ Validation passed` (one directory warning, no icon; it does not change the result) |
| `git diff --check dcd2e13…HEAD` | no output, exit 0 |
| `/tmp/rev06/probe1.sh` (project path with a space) | I2 reproduced (the wrong line was removed); M1 reproduced (exit 1); M2 reproduced (front matter removed) |
| `/tmp/rev06/probe2.sh` | I3 reproduced (`until` None after "confirmed again"); `\f` shifts the line numbers; the fence-line removal was accepted; the session-start hook printed valid JSON |
| `/tmp/rev06/probe3.sh` (this repo's `CLAUDE.md` in a temp project, 19 everyday rules) | 6 of 19 exit 3; 3 of those through `use` + `not` only (I1) |
| `/tmp/rev06/probe4.sh` | "Use ruff, not flake8" refused against "Use pnpm, not npm"; "Never commit secrets" against "Never commit to main" (I1) |
| `/tmp/rev06/probe5.sh` | C1 reproduced for "Do not mock …" and "Never rebase …" |
| Trial merge with `feat/05-failures` in a throwaway detached worktree (removed afterwards); `/tmp/rev06/probe6.sh` | `learn`: related line → exit 3; `--replaces-line` → line removed, rule kept; duplicate → "confirmed again"; related rule → exit 3; `--replaces r1` → r1 `replaced`, r2 `replaces: ["r1"]`. `python3 -m unittest tests.test_failures tests.test_relatedness tests.test_clean` on the merged tree: 60 tests OK. Only `tests/test_e2e_runner.py` conflicts. |
| Session start with two 500-line instruction files (1,000 candidates) | 0.29 s wall clock, valid JSON |

What checked out by hand:
- `--replaces-line` keeps CRLF on the lines it does not touch, and keeps the file mode.
- `--replaces-line` refuses a symbolic link, a path outside the project, the plugin's own files, `README.md`, line 0, a line past the end, and a missing file. Each exits 2 and leaves the ledger, the rendered files and the targets byte-identical.
- The removed text is redacted in the history and in the output.
- No hook path changed in a way that could exit non-zero: `size_notice` runs isolated through the dispatcher.
- The approval guard did not change. The new flags are ordinary single-quoted arguments, so the approval cannot be widened through them.

## Documentation conflicts and unresolved decisions

- None of the design documents conflict with the implementation. C1 and I1 come from choices the issue left to the implementer: which words are stop words, and how the overlap rule treats generic words. When fixing them, record the polarity rule and the generic-word exclusion in `docs/decisions.md` (D15 style), because they change what "duplicate" and "related" mean in the issue's own words.
- The `--force-new` flags added to `tests/test_redaction.py`, `tests/test_until.py` and `tests/test_scope_patterns.py` are a symptom of I1: rules such as "Rule date:…" and "Rule tag:…" were refused against each other. After I1 is fixed, those flags should mostly no longer be needed.

## Recommended remediation order

1. **C1:** polarity-aware `duplicate`; add the table pairs and a CLI test.
2. **I1:** ignore generic and polarity tokens when counting shared tokens for `related`; add a context gate for `rest`; add the table pairs. Rerun the 19-rule sample, aiming for no refusal through `use` + `not` alone.
3. **I2:** one line-numbering method for the refusal and the removal; U+2028 and `\f` tests.
4. **I3:** a duplicate that adds `until`, enforcement or a new reason is not silently confirmed.
5. **M2, then M1, then M3.**

## Final verdict

**Changes required.** C1, I1, I2 and I3 block approval. M1–M3 can follow in the same remediation without further review.
