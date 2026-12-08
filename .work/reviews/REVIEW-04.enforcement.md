# REVIEW-04: Stop a rule being broken again (enforcement)

- Branch: `feat/04-enforcement`, range `856d9b0..HEAD` (7 code commits + 1 work-log commit)
- Issue: `main:.work/issues/ISSUE-04.enforcement.md`
- Read first: PRD-01, design record (Q8, Q11 redaction, open risks), `harness-facts.md`
- Reviewer: cold review. I changed no code or tests.
- Out of scope: ISSUE-01 findings already listed in `feat/01-foundation:.work/reviews/REVIEW-01.foundation-and-remember.md`. One of them, all-or-nothing handler dispatch, makes finding I-1 worse; that is noted there.

## Production-readiness verdict

**Not ready to merge as is.** The main paths work and are well tested: never-rules, the remind-then-block ladder across sessions, safe concurrent counting, the `nsit` exemption, deny reasons, and the rendered "Enforced:" sentence. The suite is green on Python 3.9 and 3.14. But three confirmed defects let a rule silently stop doing what it was written to do:

1. One bad glob turns off every path block in the project.
2. Redaction rewrites block regexes into different regexes.
3. Brace globs, which the shared matcher supports, are refused by `--block-paths`.

Each fix is small.

## Acceptance-criterion matrix

| # | Criterion | Status | Evidence |
|---|-----------|--------|----------|
| 1 | `--block-command '\bnpm\b'` denies `npm install x`, passes `pnpm install x`. The reason has id, text, why, author, date, plus update and retire instructions | **Satisfied** | `enforce.py:73-83`, `check_bash` at `:154-174`. Tests `BlockCommandTest.test_denies_…`, `test_passes_…`. I ran it by hand: deny, then no output for `pnpm`. |
| 2 | `--detect-command '\bnpm\b'`: the first break is allowed with the reminder; the second (also in a new session) is denied. The ledger has 2 `broken`, 1 `escalated`, `mode: block`; the rendered line says it is enforced | **Satisfied** | `_count_breaks` at `:125-151`. Tests `test_first_break_…`, `test_second_break_in_a_new_session_…`, `test_after_escalation_…`, `test_concurrent_breaks_…` (6 parallel hook processes give exactly 1 remind and 5 denies, with `breaks == 2`). |
| 3 | `--block-paths 'src/checkout/**' --until merged:redesign` denies an Edit of `src/checkout/a.ts`; after the merge the Edit is allowed and the rule is ended | **Partial: blocked by ISSUE-03** | The deny half works (`check_paths` at `:188-203`, `BlockPathsTest`). `--until` does not exist on this branch. `ended_before_block` (`:119-122`) is a stub that returns `False`, as the issue allows ("tests for the condition interplay land with whichever issue merges second"). This stays open until ISSUE-03 merges and wires it. The symlinked-folder case also fails the deny half (I-4). |
| 4 | `nsit retire r3 --why '…'` is never blocked by any rule | **Satisfied at the hook level** | `check_bash` returns early on `guard.is_own_command` (`:159`). Test `test_never_blocks_the_plugins_own_commands`. I probed chained, substituted, newline and line-continuation forms: all denied, so none counts as an own command. `nsit retire` itself does not exist until ISSUE-03 (`invalid choice: 'retire'`), so the block message's advice cannot be followed on this branch yet. |
| 5 | Commands and paths that do not match are never touched; a rule that is not active never blocks | **Satisfied** | Tests `test_passes_a_command_that_does_not_match`, `test_paths_that_do_not_match_or_lie_outside_the_project_pass`, `InactiveRuleTest`. A ledger transaction is opened only when a detect rule matches. Caveat: I-2 makes a different command match than the one the person wrote. |
| 6 | `scripts/test` passes on both Pythons | **Satisfied** | 94 tests OK on 3.9.6 and on 3.14.2 (see evidence). |

Required details:

| Detail | Status |
|--------|--------|
| `--block-command` repeatable, no comma splitting | Satisfied (`register`, test `test_more_than_one_pattern`) |
| `--block-paths 'glob[,…]'` | **Partial**: braces are refused (I-3) |
| `mode` is `block` with `--block-*` and `remind` with only `--detect-command`; `breaks` starts at 0 | Satisfied (`_set_mode`, tests) |
| An invalid regex or glob exits 2 | **Partial**: an invalid regex exits 2; an invalid glob such as `[z-a]` exits 0 (I-1) |
| Globs use the same matcher as folder scopes (ISSUE-02) | **Partial**: there is a separate copy that differs from `feat/02-scope` (I-3, Q-1) |
| Re-check the end condition before blocking | Hook point only (`ended_before_block`), as above |
| Deny-reason format, including "Blocked since … after n breaks" and "It was broken twice…" | Satisfied |
| Reminder `additionalContext` text | Satisfied, byte-for-byte |
| File tools `Write`/`Edit`/`MultiEdit`/`NotebookEdit`; `file_path` inside the project | Satisfied (`notebook_path` too) |
| Rendering: `Enforced: <what> is blocked.`, in words when simple | Satisfied (`command_words`, `EnforcedLineTest`) |
| Break counts persist across sessions | Satisfied |

## Findings

### Critical

None.

### Important

#### I-1. An invalid glob is accepted, and then turns off every path block in the project (fails open)

- **Where:** `solution/lib/nsit/features/enforce.py:27-41` (validation never compiles the glob); `solution/lib/nsit/globs.py:59,81` (where the error is raised); `enforce.py:198-199`.
- **Violates:** ISSUE-04, "An invalid regex or glob exits 2". CLAUDE.md, "A hook never exits non-zero by accident". The exit is 0, but the hook answers nothing, so every rule is skipped.
- **Reproduce:**
  ```sh
  nsit remember 'R1' --why x --block-paths 'src/[z-a]/**'       # exit 0, rule kept
  nsit remember 'Leave checkout' --why y --block-paths 'src/checkout/**'
  printf '{"session_id":"s","tool_name":"Edit","tool_input":{"file_path":"%s/src/checkout/a.ts"}}' "$PWD" \
    | nsit hook pre-tool-use                                     # no output: the Edit is allowed
  cat .claude/never-say-it-twice/state/errors.log                # PatternError: bad character range z-a
  ```
- **Impact:** `_translate` turns `[z-a]` into a reversed character range. `re.compile` raises on every `PreToolUse` for a file tool. The dispatcher catches the error, logs it and answers nothing, so all path rules stop blocking until someone notices `errors.log`. The rendered file still claims "Enforced: writes to … are blocked." The all-or-nothing dispatch listed in REVIEW-01 makes this worse, but the root cause is here: an option that is accepted but cannot be compiled.
- **Fix:** in `_globs`, compile each glob through the matcher, for example by calling `globs.matches("", [glob])` inside `try/except re.error`, and raise `ArgumentTypeError`. Better still, use ISSUE-02's `globs.check`/`globs.parse` once the copies are merged. Also make `check_paths` skip a rule whose glob does not compile (the way `_search` skips a bad regex), so that one hand-edited glob cannot disable the others. Add a CLI test for `--block-paths 'src/[z-a]/**'` that expects exit 2.
- **Blocks approval:** yes.

#### I-2. Redaction rewrites a block or detect regex into a different regex, silently

- **Where:** the patterns are stored through `remember.keep` → `redact_all(rule)` (`solution/lib/nsit/features/remember.py:56`) and again by `persist.write_json`. `_regex` (`enforce.py:17-24`) checks the pattern before redaction, never after.
- **Violates:** ISSUE-04 / design record Q8: the rule must block "the action that breaks it". This is not a redaction defect: redacting persisted strings is required (Q11). The defect is that the stored pattern is no longer the pattern that was validated and shown to the person.
- **Reproduce:**
  ```sh
  nsit remember 'No tokens on the command line' --why 'they leak to history' --block-command 'token=\S+'
  # prints "Enforced: commands matching `token=[redacted]` are blocked."; the ledger has 'token=[redacted]'
  # '[redacted]' is now a character class {r,e,d,a,c,t,…}:
  #   'curl https://x?token=xyz9'  → allowed (it should be blocked)
  #   'echo token=red'             → denied
  ```
- **Impact:** a plausible rule for this plugin ("never put a token, password or API key on the command line") gets the wrong behaviour in both directions, with no error. The person sees only "Something that looked like a secret was replaced", which reads as reassurance, not as "your rule is broken". The same happens to any `key=`-shaped pattern (`password=`, `api_key:`, `auth=` …) and to a long hex- or base64-like literal in a regex.
- **Fix:** in `_regex` (and in `_globs`), reject a value when `redact(value) != value`: exit 2 with a hint such as "this pattern looks like a secret and cannot be kept; write it without the `=`/value part, e.g. `--block-command '\btoken='`". The rule stays redaction-safe and never changes meaning. Add a test.
- **Blocks approval:** yes.

#### I-3. `--block-paths` refuses brace globs, which the shared matcher and folder scopes support

- **Where:** `solution/lib/nsit/features/enforce.py:28` (`value.split(",")` splits inside `{…}`) and `:37`.
- **Violates:** ISSUE-04, "Globs use the same matcher as folder scopes (ISSUE-02)". `globs.py`'s own docstring says "`{a,b}` is either". On `feat/02-scope`, `--paths` uses `globs.parse`, which splits only at top-level commas.
- **Reproduce:**
  ```sh
  nsit remember 'Leave api and web' --why x --block-paths 'src/{api,web}/**'
  # exit 2: argument --block-paths: unbalanced brackets: 'src/{api,web}/**'
  nsit remember 'Leave tsx' --why x --block-paths '*.{ts,tsx}'      # exit 2 as well
  ```
- **Impact:** a person who writes the same glob for `--paths` and `--block-paths` is refused, with a misleading message. `test_globs.py` tests braces at module level, so the suite looks covered while the CLI path is broken.
- **Fix:** split at top-level commas only (reuse `globs._split_top`, or `globs.parse` from ISSUE-02 when the copies are merged), and add a CLI test with a brace glob.
- **Blocks approval:** yes. It is cheap, and it touches the same lines as I-1.

#### I-4. A path block is bypassed through a symlinked folder

- **Where:** `solution/lib/nsit/features/enforce.py:179-185` (`project_path` matches only the fully resolved path).
- **Violates:** ISSUE-04 criterion 3 / Q8: "denies an `Edit` of `src/checkout/a.ts`".
- **Reproduce:**
  ```sh
  nsit remember 'Leave checkout' --why redesign --block-paths 'src/checkout/**'
  mkdir -p shared/checkout src && ln -s ../shared/checkout src/checkout
  printf '{"session_id":"s","tool_name":"Edit","tool_input":{"file_path":"%s/src/checkout/a.ts"}}' "$PWD" \
    | nsit hook pre-tool-use          # no output: allowed, because realpath gives shared/checkout/a.ts
  ```
- **Impact:** symlinked package folders are common in monorepos and workspaces. Claude edits exactly the path the rule names and is not stopped.
- **Fix:** check both the lexical project-relative path (`os.path.normpath(os.path.join(root, value))` relative to `root`, or to the unresolved root) and the resolved one, and deny if either matches. Keep the "outside the project" test on the lexical path, so that a symlink inside the project pointing outside is still judged by the name Claude used. Add a test.
- **Blocks approval:** no, but fix it in the same pass.

### Minor

#### M-1. A capped break command can keep a prefix of a secret

- **Where:** `enforce.py:142`: `redact(ledger.cap(command, COMMAND_LIMIT))` caps first and redacts second.
- **Violates:** design record Q11 / CLAUDE.md: every persisted string goes through redaction. Here redaction sees a truncated token, which is too short to match.
- **Reproduce:** detect `\bnpm\b`, then run `npm publish <176 × x> <a GitHub personal access token: `ghp_` and 36 letters and digits>`. The ledger `broken` detail ends in `ghp_Zx9Qw3…`.
- **Impact:** about 10 characters of a token prefix are kept in the git-tracked ledger. That is low risk, but it breaks the "secrets are never kept" promise.
- **Fix:** `ledger.cap(redact(command), COMMAND_LIMIT)`, plus a test with the secret near the cap.
- **Blocks approval:** no.

#### M-2. The re-render after an escalation runs outside the lock and can write a stale file

- **Where:** `enforce.py:149-150`.
- **Scenario:** process A escalates r1, commits, loads. Process B escalates r2, commits, loads and renders. A then writes its older render, so `.claude/rules/never-say-it-twice.md` lacks "Enforced:" for r2 until the next render. Blocking still works, because it reads the ledger. Only the rendered line is stale.
- **Fix:** render inside the transaction from `data`, or take the lock around load+render. `remember.keep` has the same pattern (ISSUE-01), but parallel hook calls make it likelier here.
- **Blocks approval:** no.

#### M-3. `tests/test_globs.py` tests a private module directly

- **Where:** `tests/test_globs.py:9-10`.
- **Violates:** CLAUDE.md: "Test through the CLI and `nsit hook`, not private functions."
- **Impact:** this is how I-1 and I-3 were missed. The matcher handles braces and its tests pass, but the CLI refuses braces, and an invalid glob is never compiled at the CLI.
- **Fix:** keep the table if the team agrees, but drive each case through `nsit remember --block-paths <glob>` plus a `pre-tool-use` Edit event (or through `--paths` once ISSUE-02 merges). At the very least, add CLI tests for braces and an invalid range.
- **Blocks approval:** no.

#### M-4. Case variants of a blocked path pass on a case-insensitive filesystem

- **Where:** `globs.py:81` (case-sensitive match), `enforce.py:184` (`realpath` does not fold case on macOS).
- **Reproduce:** `--block-paths 'src/checkout/**'`, then an Edit of `<root>/src/CHECKOUT/new.ts` on default APFS writes into the same folder and is allowed.
- **Impact:** low. Claude normally uses the real casing, but nothing stops a mismatch.
- **Fix (optional):** on case-insensitive volumes, compare case-folded paths, or match against the on-disk casing of existing parents. Recording it as a known limit would also do.
- **Blocks approval:** no.

### Questions (not defects)

- **Q-1. Two `globs.py` copies will conflict on merge.** `feat/02-scope` adds a different `solution/lib/nsit/globs.py` with a different API (`check`, `parse`, `matches` taking a list only, normalising `..`, no `[...]` classes) and different docstring semantics. Merging both branches is an add/add conflict. The issue says "let the later merge keep one copy". Decide which semantics win, in particular whether `[abc]` is a class or literal text, and delete `enforce._globs` in favour of the shared `parse`/`check`, which also fixes I-1 and I-3. Both branches also add `rule_sentence` to `registry.py` with slightly different docstrings, which is a trivial conflict.
- **Q-2. Should a break count when the command never runs?** A detected command is counted at `PreToolUse`. In `default` permission mode the person may then decline the prompt, and it still counts as a break and can escalate. The issue says to count at `PreToolUse`, so this follows the spec, but it may surprise people. Consider stating it in the docs.
- **Q-3. "Patterns are anchored to command words"** (design record, open risks) is not enforced: `re.search` matches anywhere, so a pattern like `npm` also hits `pnpm`. If the mitigation is meant to be guidance to Claude (the protocol text), fine. If it was meant to be code, it is missing. The rendered "`npm` commands" for the unanchored `npm` slightly overstates how precise the rule is.
- **Q-4. The block advice points at commands that do not exist yet.** `nsit update` and `nsit retire` arrive with ISSUE-03. Until then a blocked Claude is told to run a command that fails with exit 2. Merge order should keep ISSUE-03 close behind.

## Test, lint and manual evidence

| Command | Result |
|---------|--------|
| `scripts/test` | `== Python 3.9.6 (/usr/bin/python3)` 94 tests OK; newest `python3` (3.14.2) 94 tests OK. Noise: `ResourceWarning: unclosed file` lines in the full run. The concurrent enforce test passes alone with `-W error::ResourceWarning`, so they come from elsewhere in the suite. Not a defect of this branch. |
| `shellcheck solution/bin/nsit` | clean |
| `claude plugin validate solution` | `✔ Validation passed` |
| `git diff --check 856d9b0..HEAD` | clean |

Manual runs against temporary git projects (`CLAUDE_PROJECT_DIR` set, `nsit` and `nsit hook pre-tool-use` driven directly):

- Never-rule deny and pass, detect remind and escalate: as specified.
- Guard probes. All of these were **denied** by the `\bnpm\b` rule, so none counted as an own command: `nsit list\nnpm i`, `nsit list $(npm i)`, `nsit list "$(npm i)"`, `nsit list 'x' \⏎npm i`, `env nsit list; npm i`. These were **allowed** (own commands): `nsit retire r1 --why 'npm is fine'`, `  nsit help`, `\tnsit show r1`, `nsit list 'npm'`.
- Malformed events (`''`, `null`, `[]`, string `tool_input`, numeric `command`, NUL in `file_path`, non-JSON): exit 0 every time, with no output or valid JSON; errors were logged.
- Paths with spaces and non-ASCII (`docs/my notes/a b.md`, `dóc/é.md`): denied correctly. Relative `file_path`: resolved from the project root. A symlinked project root (`CLAUDE_PROJECT_DIR` is a symlink): denied correctly. `~/x` and an empty path: ignored.
- I-1, I-2, I-3, I-4, M-1 and M-4 were reproduced as shown above.

## Documentation conflicts and unresolved decisions

- The glob semantics differ between this branch and ISSUE-02 (Q-1); `[abc]` and trailing-`/` depth handling need one decision.
- AC3's "lift on condition" depends on ISSUE-03's single-rule check; the `ended_before_block` hook point is ready for it.
- The design record's "patterns anchored to command words" mitigation (Q-3) is not implemented in code.

## Recommended remediation order

1. **I-1 and I-3 together:** validate `--block-paths` with the shared matcher (top-level comma split, compile-check), and make `check_paths` tolerate one bad stored glob. Ideally adopt ISSUE-02's `globs.parse`/`check` now and resolve Q-1 in the same step.
2. **I-2:** reject block and detect patterns (and globs) that redaction would change.
3. **I-4:** match the lexical path as well as the resolved one.
4. **M-1:** redact before capping.
5. **M-3:** add CLI-level tests for braces, an invalid range, a redaction-shaped pattern and a symlinked folder. They would have caught 1–3.
6. **M-2, M-4, and Q-2 to Q-4** when convenient, or as notes for ISSUE-03 and ISSUE-08.

## Final verdict

**Changes required.** I-1, I-2 and I-3 block approval. Each leaves a rule that looks enforced but is not, or refuses a valid one. All three are small, local fixes in `enforce.py` (and possibly `globs.py`), with no design change.
