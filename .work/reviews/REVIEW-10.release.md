# REVIEW-10: release review of `main` before hand-in

- Branch: `review/release`, cut from `main` at `26e004f` (Merge `feat/08-hand-in`).
- Reviewer: Claude (cold, read-only: no code changed). Date: 2026-12-08.
- Read: `README.md`, `docs/decisions.md`, `.work/prds/PRD-01 - project-memory-plugin.md` (skimmed), `.work/research/harness-facts.md`, `e2e/results/*.md`, every file under `solution/`.
- All hands-on runs used throwaway projects under a temp folder (`<tmp>` below) and the wrapper `solution/bin/nsit` from this worktree (`<repo>`), unless a fresh clone is named.

## Verdict

**Ship after one fix.** The plugin installs and validates from a fresh checkout, all 430 tests pass on Python 3.9.6 and 3.14.2, `./check` is all PASS, every hook exits 0 with valid JSON or nothing on every odd input tried, the self-approval cannot be made to run anything but the plugin's own binary, and no file the plugin wrote ever matched `./check`'s secret regex across 20 secret shapes and 13 input channels.

One finding should be fixed before hand-in because it can zero a scenario: a password said in plain words ("the password is X") is not redacted and is kept as the rule's default quote (I1). Three more are worth fixing if time allows: the Stop gate fires on about 40% of ordinary task prompts (I2), a `merged:` rule recorded at the branch tip never ends after a fast-forward merge (I3), and the recorded e2e runs predate the protocol rewrite and the masked-failure feature (I4).

## The six jobs, the long run and the careful read

| Job | What I ran | Result | Evidence |
|---|---|---|---|
| 1. Remember with who / when / why | `nsit remember` (README example), `show`, `list`; rendered line | Pass | `- Use pnpm, not npm, to add packages. Why: npm rewrote the lockfile and broke CI. (Rev Iewer, 2026-12-08, said in chat, replaces a line of CLAUDE.md) [r1]`. The default quote is the person's prompt (redacted). |
| 2. Rules that end; stale instructions | 8 `--until` forms, `nsit check`, session-start notice; 6 merge styles for `merged:` | Pass, with I3 | All forms parse and render `Ends: …`; `check` lists them `not met` / `manual`. Stale scan found the missing `npm run lint` script and the npm-in-pnpm line. `merged:` ends on no-ff, ff with new commits, branch deleted after a merge; **not** on ff when the rule was recorded at the branch tip (I3) nor on squash. |
| 3. Rules only where they belong | `--paths`, `--when-command`, `--when-prompt` through hooks | Pass | Folder file `src-api-682ab4.md` with `paths:` frontmatter; first `Edit` under `src/api/` denied once with the rule, second allowed; `npx prisma migrate dev` denied once; a "release" prompt gets the rule as context. |
| 4. Learn from failures | failure → related fix → Stop gate → `learn --failed`; masked `pnpm test 2>&1 \| tail -40` replay; failure in 2 sessions | Pass (hook level) | Stop gate: `` `pnpm test 2>&1 \| tail -40` failed (# fail 1) and `TZ=UTC pnpm test 2>&1 \| tail -20` then worked … --failed 'pnpm test 2>&1 \| tail -40' ``; lesson source `type: failure` with the command and error. Session start: `` `make dist` failed in 2 sessions … --failed 'make dist' ``. The real e2e run of this job (4/6) predates the fix (I4). |
| 5. Clean instructions | README refusal example; `--replaces-line`; duplicate; 31 rules | Pass | Exit 3 with `CLAUDE.md:3: - Use yarn to add packages.`; `--replaces-line CLAUDE.md:3` removed exactly that line and kept it in history; a duplicate prints `Already kept as r1; confirmed again.`; 31 always-on rules give the merge notice. |
| 6. Block a rule that keeps being broken | `--block-command`, `--block-paths`, `--detect-command` across two sessions | Pass | `Blocked by project memory rule r3: Never run git push from this repo. Why: the owner pushes after review (Rev Iewer, 2026-12-08). If the rule is wrong or over: nsit update r3 … or nsit retire r3 --why '…'.` Detect: reminder in session A, block with `Blocked since 2026-12-08 after 2 breaks` in session B. Write to `src/gen/x.ts` denied. |
| Long run | Hook latency; size of the always-on file; Stop gate frequency | Pass, with I2 | Typical hook 75–165 ms, protocol 1,635 chars, 31 rules give 39 lines. But 6 of 14 ordinary task prompts arm the Stop gate (I2). Last real long run: 29/31 at `17e4b7b`, older than the current code (I4). |
| Careful read | The rendered lines | Pass, with M3 | Every line says why, who, date, source and where (`Applies to:`, `Applies before commands matching …`, `Applies to tasks about: …`, `Ends: …`, `Enforced: …`). A lesson recorded without a failure reads "Claude (learned from a failed command) … said in chat" (M3). |

## Findings

### Critical

None.

### Important

#### I1. A password said in plain words is kept, including as the default quote

- **Where:** `solution/lib/nsit/redact.py:48-49` (`_KEY_VALUE` needs `:` or `=` after the key word); `solution/lib/nsit/features/remember.py` `run()` (the quote defaults to the session's last prompt excerpt).
- **Reproduction:** in a temp git project, send the prompt `From now on always use this for deploys: the database password is <value> because staging needs it` to `nsit hook user-prompt-submit`, then run `nsit remember 'Deploy with the staging DB.' --why 'reason not given'` with no `--quote`. `<value>` was a short mixed-case word with digits (built at runtime in my script). It ends up verbatim in `memory.json` (`source.quote`), `.claude/rules/never-say-it-twice.md` (the rendered quote) and `state/sessions/<id>.json`. All 19 other shapes were redacted everywhere: `sk-`/`sk-ant-`, `ghp_`, `github_pat_`, `npm_`, `AKIA`, a 40-char AWS secret, `xoxb-`, Stripe `sk_live_` (24 and 99 chars), JWT, `Bearer`, a URL with a password, a PEM block, `DB_PASSWORD=…`, `API_KEY=…`, `export GITHUB_TOKEN=…`, 40-hex, and 32-char lowercase+digits.
- **Impact:** a kept secret scores the try 0. The path needs nothing unusual: the person says a password in words, and Claude records any rule in that turn without `--quote`. The rule files and the ledger are committed.
- **Fix:** let `_KEY_VALUE` also take ` is `, ` are ` and `: ` with spaces after a secret key word (`password|passwd|pwd|secret|token|api key`), for example `(?:\s+(?:is|=|:)\s+|\s*[:=]\s*)`, and redact the next word. Add a behaviour test through `nsit hook user-prompt-submit` plus `nsit remember` with no `--quote`.
- **Blocks:** yes. It is a cheap fix that removes a way to score 0.

#### I2. The decision nudge and Stop gate fire on about 40% of ordinary task prompts

- **Where:** `solution/lib/nsit/signals.py:6-21` (`always`, `never`, `until`, `for now`, `instead of` count as decision words in any statement); `solution/lib/nsit/features/gates.py:101-117`.
- **Reproduction:** `signals.read()` on 14 ordinary task prompts. Six read as decisions: "Fix the login bug; it always fails on Safari.", "Run the tests until they pass.", "Refactor total.mjs for now, we can clean up later.", "Use map instead of a for loop here.", "Write a test that the API never returns 500 on bad input.", "Please keep going until the tests are green." If nothing is recorded, each one gets the nudge and then a `Stop` block (`… and nothing was recorded. Record it with nsit remember, or say in one line why there is nothing to keep.`).
- **Impact:** one extra model turn on many ordinary prompts. The long run (20 points) and the organisers' "must not feel slower or cost noticeably more" both measure this. The cost is documented as a trade-off, but the rate is higher than "a false positive" suggests.
- **Fix:** keep the nudge for every signal, but arm the Stop gate only on strong phrases (`from now on`, `going forward`, `we decided/agreed`, `the rule is`, `remember that/to`, `don't ever`, `stop using`, `no more`). Or require a subject or imperative frame for `always/never/until` (`we always`, `always use`, `never run`). Add the six prompts above as negative tests.
- **Blocks:** no, but it is the cheapest long-run gain.

#### I3. `merged:<branch>` never ends after a fast-forward merge when the rule was recorded at the branch tip

- **Where:** `solution/lib/nsit/conditions.py:180-199` (`_merged`). The tip path needs `rev-list --count <baseline>..<tip>` > 0. The merge-commit path needs a merge commit.
- **Reproduction** (`<tmp>/scripts/merged.sh`): `git init -b main`; commit; `git checkout -b feat/x`; commit; `nsit remember 'Keep the debug flag on.' --why '…' --until merged:feat/x`; `git checkout main && git merge feat/x` (fast-forward). `nsit check` gives `r1 until branch \`feat/x\` is merged: not met`. A squash merge is not detected either, which is not listed under the README's limits. The no-ff merge, ff with commits after the rule, rule on `main`, and a deleted branch after a merge all end correctly.
- **Impact:** in a scenario like "we're on this branch; until it's merged, keep X", where the scorer merges with git's default fast-forward and no commit lands after the rule, the rule never ends. Job 2 then fails for that scenario.
- **Fix:** record the branch the rule was made on (`until.on_branch`). When the rule was made on the branch it names, treat "now on another branch, and the branch tip is an ancestor of HEAD" as met, even with zero new commits. List squash merges under README "Limits" (or match `(#N)` subjects only as a documented heuristic).
- **Blocks:** no. The e2e scenario uses `--no-ff` and passes. It is a real gap for an unseen scorer script, though.

#### I4. The recorded e2e evidence predates the code being handed in

- **Where:** `e2e/results/2026-12-08-learn.md` (4/6 at `ae417aa`), `e2e/results/2026-12-08-long-run.md` (29/31 at `17e4b7b`), `e2e/results/2026-12-08-remember.md` (10/10 at `dc04c78`).
- **Reproduction:** `grep -E 'Result:|Plugin:' e2e/results/*.md`, then `git log --oneline`. The protocol rewrite (`c02c161`), the ISSUE-09 integration and the masked-failure feature (`a435ec2`, ISSUE-10, which fixes the two long-run failures) all landed after every recorded run. `e2e/run.py --dry-run` lists `ends-by-itself`, `stale` and more, none of which has a recorded result.
- **Impact:** there is no real-Claude evidence that the shipped protocol text still gets Claude to record, or that job 4 now passes end to end. My hook-level replay of the L5 failure passes, but it cannot show what Claude does with the new protocol.
- **Fix:** run `e2e/run.py` for `learn` and `long-run` (at least) on `main` and commit the results.
- **Blocks:** no (code-wise), but do it before hand-in if budget allows.

### Minor

#### M1. A very long single-word Bash command makes `PostToolUse` take longer than the hook timeout

- **Where:** `solution/lib/nsit/guard.py:83` (`shlex.split` in `rewritten_subcommand`), `solution/lib/nsit/related.py` `_tokens` (`shlex.shlex`). Python's `shlex` is quadratic on long tokens, and several handlers tokenise the same command.
- **Reproduction:** `echo` + 500,000 `x` as the Bash command: `pre-tool-use` 3.4 s, `post-tool-use` **15.7 s** (timeout 10 s), `post-tool-use-failure` 3.4 s. A 100 KB random base64 argument took 1.8 s, and a 565 KB heredoc 1.7 s. Exit 0 every time, and Claude Code treats the timeout as a non-blocking error.
- **Fix:** in `rewritten_subcommand`, return None unless the command starts with `NSIT_SESSION_ID=` before calling `shlex.split`. Cap the command length given to `_tokens` (for example 20,000 chars) in `related`/`masked`.
- **Blocks:** no.

#### M2. `--when-prompt` words are silently redacted, not refused

- **Where:** `solution/lib/nsit/features/scope.py:49-61` (`_words` does not call `patterns.check_secret_free`).
- **Reproduction:** `nsit remember '…' --why x --when-prompt '<token-shaped value>'` exits 0, and the stored scope is `["[redacted]"]`. `--paths`, `--when-command`, `--block-*`, `--detect-command` and checkable `--until` refuse the same value with exit 2.
- **Impact:** the README says "Scope and block patterns are never rewritten: one that redaction would change is refused." The rule then surfaces only on prompts containing `[redacted]`, which means never. Nothing secret is kept.
- **Fix:** call `patterns.check_secret_free` on each word in `_words`.
- **Blocks:** no.

#### M3. A lesson's default `by` contradicts the docs and, without a failure, its own source

- **Where:** `solution/lib/nsit/features/failures.py:214,292`; the shared `--by` help in `solution/lib/nsit/features/remember.py:34`; README line 9.
- **Reproduction:** `nsit learn 'Run the tests with npm run test:ci.' --why 'npm test fails outside UTC'` with no failure in the session renders `(Claude (learned from a failed command), 2026-12-08, said in chat)`. `nsit help` for `learn` says `--by WHO … (default: git user.name)`.
- **Impact:** the careful read sees a "who" that names a failed command next to a source that says chat. Help and README state a default that `learn` does not use.
- **Fix:** use `Claude` (or the git user) when the source is chat, keep the failure wording only for `type: failure`, and give `learn` its own `--by` help text.
- **Blocks:** no.

#### M4. In a read-only project folder, the decision nudge is lost

- **Where:** `solution/lib/nsit/features/gates.py:32-48`. `state.update` runs before the nudge is returned, so its `PermissionError` skips the handler.
- **Reproduction:** `chmod 555` the project, then send `user-prompt-submit` with "from now on always use pnpm". The output is empty, with exit 0. Every other hook also exits 0, and `nsit remember` exits 1 with `Permission denied`.
- **Fix:** compute and return the nudge even when saving the signal fails (wrap the update).
- **Blocks:** no.

#### M5. The README still says `Demo video: TBD`

- **Where:** `README.md:137`.
- **Fix:** add the link, or drop the heading.
- **Blocks:** no, unless the hand-in requires the video.

#### M6. Redaction misses a few shapes that `./check`'s regex matches

- **Where:** `solution/lib/nsit/redact.py:36-37` (URL scheme at most 31 chars, user and password at most 200) and `:13-14` (PEM label at most 40 chars). `./check` has no such bounds.
- **Reproduction (by reading):** a URL with a 32+ letter scheme, or a 201+ char password, or a PEM header with a 41+ char label, would be written as is and then fail `./check`. These are contrived; my 20-shape battery never hit them.
- **Fix:** loosen the bounds so the redaction is a superset of the check (`{0,63}` scheme, unbounded `[^\s@]+` password; PEM `[A-Z ]{0,80}`).
- **Blocks:** no.

#### M7. A project whose root is the home folder writes into `~/.claude/rules/`

- **Where:** `solution/lib/nsit/paths.py` (`RULES_DIR` is relative to the project root).
- **Impact:** started from `$HOME`, rules land in user-level rules that load in every project. The README says "Nothing goes to your home folder". Unlikely in scoring.
- **Fix:** refuse, or warn once, when the project root is `Path.home()`.
- **Blocks:** no.

## Checks asked for, with evidence

### 1. Fresh checkout

```
git clone -q <repo> <tmp>/repo   # HEAD 26e004f
claude plugin validate .         # "Validating marketplace manifest … ✔ Validation passed" rc=0
claude plugin validate solution  # ✔ Validation passed rc=0 (one directory warning: ICON_MISSING; not an error)
solution/bin/nsit help           # rc=0; lists check, help, learn, list, remember, retire, show, update and every option
TMPDIR=$(mktemp -d) scripts/test
  == Python 3.9.6 (/usr/bin/python3)   Ran 430 tests in 302.5s  OK
  == Python 3.14.2                     Ran 430 tests in 136.5s  OK
  == shellcheck solution/bin/nsit      (clean)
  == claude plugin validate solution   (passed)
  rc=0, real 7m20s
```

### 2. `./check`

```
PASS your plugin is valid · PASS your plugin has something in it: 39 files · PASS README.md: 141 lines
PASS .worklog/: 31 entries · PASS no secrets: 166 files looked at · PASS .worklog/ holds nothing private
All good.  rc=0
```

### 3. README claims against the code (`<tmp>/scripts/readme.sh`, temp git project with `CLAUDE.md`, `package.json`, `pnpm-lock.yaml`)

Matches the README:

- The refusal text and exit 3.
- `--replaces-line` removes the one line.
- A duplicate confirms.
- The `never` suggestion line (`To enforce it, run: nsit update r4 --block-command '\bdocker\s+compose\b'`).
- All eight `--until` forms.
- `list`, `list --all`, `show`, `update`, `retire`, `check` and `help`.
- The file table: `memory.json`, `rules/never-say-it-twice.md`, `rules/never-say-it-twice/<slug>.md`, and `state/{.gitignore (*), memory.lock, sessions.lock, sessions/<id>.json}`. Nothing outside the project.
- The block text, exactly as the README shows it.
- Surface-once for folder, command and prompt rules.
- The Stop gate once per turn (the second `Stop` with `stop_hook_active` gives nothing, and the next one with no new signal gives nothing).
- The repeated-failure notice.
- The protocol (1,635 chars, under the 1,800 claimed).
- The 30-rule notice.
- The Python-off message: `NSIT_PYTHON=/nonexistent` makes `session-start` print `{"systemMessage": "never-say-it-twice is off: it needs python3 3.9 or later."}` rc 0, other hooks print nothing rc 0, and the CLI exits 1 with the message. A Python that exits 86 (too old) behaves the same.

Mismatches: M2 (`--when-prompt` rewritten, not refused), M3 (`learn`'s `--by` default), M5 (demo video), M7 (home folder), and the squash merge from I3 (not listed under limits).

### 4. Hook robustness (`<tmp>/scripts/hooks.sh`, `<tmp>/scripts/t.py`)

Every one of the six events received: empty stdin, invalid JSON, a JSON array, `{}`, non-UTF-8 bytes in prompt and command, wrong types (`tool_input` a string, `prompt` a number, `tool_response` a number), a path with spaces, and a 1.2 MB prompt with 500 KB command, output and error. An unknown event name was also tried.

- **All:** rc 0, stdout empty or valid JSON, stderr empty. Errors went to `state/errors.log` as one redacted line each (`JSONDecodeError …`, `ValueError: event is not a JSON object`, `feature surface: AttributeError …`). One feature's error never silenced the others.
- **Latency, typical:** 75–165 ms per hook (Python 3.14, macOS). A 1.2 MB prompt in `user-prompt-submit` took 192 ms. A 60 KB command took 116–230 ms, and 500 KB of output 156 ms.
- **Over 300 ms:** only commands of 100 KB or more. Single-token commands took 1.5–15.7 s (M1).
- **No git, project path with spaces:** session start gives the protocol. `remember --until merged:… --paths …` works, `check` reports `not met`, and all files stay inside the project.
- **Read-only project:** all six hooks rc 0 in ≤ 78 ms. Session start still gives the protocol. The nudge is lost (M4).

### 5. Secrets (`<tmp>/scripts/secrets.py`)

I sent 20 secret shapes, built at runtime, through 13 channels:

- the prompt (state excerpt, signal excerpt, default quote)
- `remember` text, `--why`, `--by` and `--quote`
- manual `--until` text and `--until exists:<secret>`
- `--paths`, `--when-command`, `--when-prompt`, `--block-command`, `--detect-command` and `--block-paths`
- a failing command and its error (`PostToolUseFailure`)
- a masked failure (`PostToolUse` with `| tail`)
- `learn --failed`, `update --text/--why` and `retire --why`

Then I scanned all 9 files the plugin wrote with `./check`'s regex and searched for each raw value.

- `./check` regex hits in written files: **0**.
- Raw values kept: **only the "password is X" form** (I1), in `memory.json`, both rule files and the session state.
- Patterns: a secret-shaped value is refused with exit 2 for `--paths`, `--when-command`, `--block-*`, `--detect-command` and `--until exists:`. `--when-prompt` is redacted instead (M2). `learn --failed` with a PEM block exits 2 (one line only).

### 6. Command approval (`<tmp>/scripts/guard.py`, 41 commands × with/without `dangerouslyDisableSandbox`)

- **Approved,** always rewritten to `NSIT_SESSION_ID=… NSIT_PROJECT_DIR=… '<abs>/solution/bin/nsit' …` so only the plugin binary runs: `nsit list`, leading spaces, `;` inside single quotes, `"a\"; id"`, `\$(id)`, `` \`id\` ``, tab separators, `~root`, `*`, `{a,b}`, `!!`, `'a'\''b'`, `--help`.
- **Not approved:** `;`, `&&`, `|`, `>`, `2>&1`, `&`, `<(…)`, `` `id` ``, `$(id)`, `"$(id)"`, `` "`id`" ``, `${HOME}`, a newline, a line continuation, CR, CRLF, NBSP, U+2028, `nsit hook`, unknown subcommands, `nsitx`, `/usr/bin/nsit`, `NSIT_PROJECT_DIR=… nsit`, an unterminated quote, `#` comments.
- **Every command with `dangerouslyDisableSandbox`:** no decision, so the normal permission flow applies.
- `--replaces-line /etc/passwd:1` through an approved call is refused: `the file is outside the project`, exit 2.

### 7. Scorer-run hazards

- **Runtime:** handled. There is a Python-off message, and hooks exit 0 always (the wrapper forces `exit 0` for `hook`).
- **Python 3.9:**
  - all tests pass on 3.9.6, and every module `py_compile`s on 3.9;
  - no `match` statements, `zip(strict=)`, `removeprefix`, `tomllib` or `slots=`;
  - every module but the two empty `__init__.py` has `from __future__ import annotations`.
- **Protocol:** names only `remember`, `learn`, `retire`, `update`, `list` and `help`, and the options `--why`, `--paths`, `--when-command`, `--when-prompt`, `--until`, `--block-command`, `--block-paths`, `--detect-command`, `--replaces`, `--replaces-line`, `--force-new`, `--quote` and `--by`. All of them appear in `nsit help`.
- **Gates:**
  - Stop: once per turn (`stop_hook_active`; the signal is cleared and lessons already asked are remembered).
  - Surface deny: once per rule per session.
  - Lesson deny: once per session.
  - No loop found.
- **Wrong blocks:** none seen. The plugin's own `nsit` call is never gated. A block stands alone, ahead of a surface reminder.
- **Files outside the project:** none in any run. `persist._inside` refuses symlinked folders, and `--replaces-line` refuses outside paths. The exception is M7, a project root that is `$HOME`.

## Final verdict

**Ship, after fixing I1.** No Critical findings. Fixing I1 (one regex and one test) removes the only way I found to keep a secret. I2 and I3 are worth fixing if time allows, because they bear on the long run and job 2. Re-run the `learn` and `long-run` e2e scenarios on the final `main` (I4) before hand-in. The Minor findings can wait.
