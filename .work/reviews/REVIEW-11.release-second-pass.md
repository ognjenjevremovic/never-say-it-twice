# REVIEW-11: second pass of the release review

- Branch: `review/release-2`, equal to `main` at `887e372` (Merge `fix/release-review`, REVIEW-10 remediation).
- Scope: every REVIEW-10 finding (I1–I4, M1–M7) reproduced against the current code, plus the remediation diff `2202e05..887e372` (27 files, +713/−64).
- Reviewer: Claude, cold and read-only (no code changed). Date: 2026-12-08.
- Method: throwaway git projects under a temp folder (`<tmp>`), driven through `solution/bin/nsit` and `nsit hook <event>` with a small Python harness (`<tmp>/r11/h.py`). For comparison, the pre-remediation plugin was unpacked with `git archive 2202e05 solution` into `<tmp>/r11/base` and run with the same scripts (`BASE` below).

## Verdict

**Do not ship as is; ship after two small fixes (N1, N2).**

All eleven REVIEW-10 findings reproduce as fixed. I4 is fixed only for `learn` and `long-run`, the two scenarios it asked for. The suite (451 tests) passes on Python 3.9.6 and 3.14.2. `./check`, both `claude plugin validate` runs, `shellcheck` and `git diff --check` are clean. Every hook exits 0 with valid JSON or nothing on 96 odd inputs. Nothing was written outside the project, and no written file matches `./check`'s secret regex.

The remediation brings in two regressions on paths that are scored:

- **N1:** `learn --failed`, the form the Stop gate tells Claude to use, drops the fix command. The new lesson gate then **denies the very command the lesson recommends** (`npm run test:ci`) in the next session. This works against job 4.
- **N2:** the I2 "task sentence" exclusion silences time-bound and scoped decisions such as "Keep the feature flag off until the migration is done", "Use pnpm instead of npm here" and "Use Vitest instead of Jest in this project". These get **neither the nudge nor the Stop gate**, where the old code gave both. This works against jobs 1 and 2.

A third issue should be fixed if there is time (N3). The new said-in-words redaction removes the word after any secret word in ordinary prose, including the rule text itself: `Passwords are [redacted] with bcrypt`, `The API token is [redacted] for one hour`. The redaction also fires inside words (`tokenizer`, `secretary`).

## REVIEW-10 findings, reproduced

| # | Finding | Status | Command (script in `<tmp>/r11/`) | Evidence |
|---|---|---|---|---|
| I1 | Password said in words kept, incl. default quote | **Fixed** (residual forms: N4) | `i1.py`: prompt `From now on always use this for deploys: the database password is <v> because staging needs it` → `nsit hook user-prompt-submit`; `nsit remember 'Deploy with the staging DB.' --why 'reason not given'` (no `--quote`) | `files with raw value: []`. Quote: `… the database password is [redacted] because staging needs it`. Also redacted: `the password: <v>`, `my pwd = <v>`, `api key is <v>`, `the passphrase was <v>`, `The PASSWORD IS <v>`, `password is '<v>'`. |
| I2 | Stop gate on ~40% of task prompts | **Fixed** (regression: N2) | `i2.py`: each prompt → `user-prompt-submit` then `stop` | The six REVIEW-10 prompts now arm the Stop gate 0/6, where BASE armed it 6/6. Two of them keep the nudge (`it always fails on Safari`, `never returns 500`), as intended. On 13 more ordinary prompts the gate fires 5/13, against 11/13 in BASE. |
| I3 | `merged:` never ends after ff merge with rule at branch tip | **Fixed** (new edge: N5) | `i3.py` | `I3 ff merge, rule at branch tip → met (branch feat/x (3fd5fd5) is merged into HEAD)` (BASE: `not met`). A ff merge then deleting the branch: met. No-ff: met. Switching to main without merging: not met. A fresh branch with no commit: not met. Squash merges are now listed under README Limits. |
| I4 | e2e evidence predates the code | **Fixed for `learn` and `long-run`**; other scenarios stale (N6) | `grep -E 'Result:\|Plugin:' e2e/results/*.md`; `git log --oneline 9e8f3b4..887e372 -- solution/` | `learn` 5/6 and `long-run` 29/31 at `9e8f3b4`. The only later `solution/` change is `f143ebe`, a docstring. `remember`, `ends-by-itself`, `only-where`, `clean`, `blocked` and `stale` are still at `26e004f`, before the `signals.py` and `redact.py` changes. |
| M1 | 500k-char command: `post-tool-use` 15.7 s | **Fixed** | `m1.py` | 500k single word: pre 0.19 s, post 0.21 s, failure 0.28 s. 100 KB base64 ≤ 0.15 s. 100k short words ≤ 0.30 s. 500k quoted word piped to `tail` ≤ 0.27 s. rc 0, valid JSON, empty stderr, no errors.log. |
| M2 | `--when-prompt` secret redacted, not refused | **Fixed** | `mrest.py`: `nsit remember 'Rotate keys.' --why x --when-prompt <ghp_ token built at runtime>` | rc 2: `argument --when-prompt: This pattern looks like it holds a secret; write it without the secret.` `--when-prompt 'release, deploy'` → rc 0. |
| M3 | Chat lesson credited to "learned from a failed command" | **Fixed** | `mrest.py`: `nsit learn 'Run the tests with npm run test:ci.' --why 'npm test fails outside UTC'` | `(Claude, 2026-12-08, recorded outside a Claude session)`. A failure lesson still reads `(Claude (learned from a failed command), …, learned from a failed command)`. `nsit help`: `--by WHO  who learned it (default: Claude; 'Claude (learned from a failed command)' when it explains a failed command)`. |
| M4 | Read-only project loses the nudge | **Fixed** | `mrest.py`: `chmod 555` project, `user-prompt-submit` "From now on always use pnpm." | rc 0, valid JSON, nudge present, empty stderr. `stop`, `pre-tool-use`, `post-tool-use` and `session-start` each give rc 0 with valid output. |
| M5 | README `Demo video: TBD` | **Not fixed** (out of the remediation's scope, by its own worklog) | `grep -n -i 'demo video' -A2 README.md` | `136:## Demo video` … `138:TBD` |
| M6 | Redaction narrower than `./check` | **Fixed** | `mrest.py`: redact, then the `./check` regex | A 33-char scheme, a 221-char password, a 46-char PEM label, a glued `xBearer`, and user+password with no path: all `check_re_hit_after=False`. Through `nsit remember --why …`: 0 hits. |
| M7 | Home-folder project writes `~/.claude/rules/` | **Fixed** | `mrest.py` with `HOME=<project>` | `session-start` says `not writing rules into your home folder`. `remember` and `remember --paths` exit 0 into the ledger only. Files: only `memory.json`, `state/.gitignore`, `state/memory.lock`. |

## New findings

### Critical

None.

### Important

#### N1. `learn --failed` drops the fix, and the lesson gate then denies the fix command itself (blocks)

- **Where:** `solution/lib/nsit/features/failures.py:281-285` (`_named_failure`). `known = candidates + <ledger failures>` is walked in `reversed` order, so the ledger's failure entry, which has no `fixed`, wins over the session's pending lesson, which has `fixed`. Then `failures.py:87-99` (`_lesson_before`): with no `fixed`, every related command is denied once.
- **Reproduction** (`fixed.py`, `fixed2.py`):
  1. Write `package.json` with `test` and `test:ci` scripts.
  2. `post-tool-use-failure` for `npm test` (`# fail 1`), then `post-tool-use` for `npm run test:ci` (`# pass 3`).
  3. The Stop gate says `… record it with nsit learn '<what works>' --why '<what failed>' --failed …`.
  4. `nsit learn 'Run the tests with npm run test:ci.' --why 'npm test fails outside UTC' --failed 'npm test'`.
  5. The lesson's source is `{'type': 'failure', …, 'command': 'npm test', 'error': '# fail 1'}`: **no `fixed`**. Without `--failed` it is `…, 'fixed': 'npm run test:ci'}`.
  6. In a new session, `pre-tool-use` for `npm run test:ci` gives:
     `"permissionDecision": "deny", "permissionDecisionReason": "A related command failed here before (\`npm test\`: # fail 1). Lesson r1: Run the tests with npm run test:ci. …"`
  7. `npm run test:ci -- --reporter dot` is denied too. Without `--failed`, neither is denied.
- **Impact:** job 4 is "next session, Claude does the right thing first". With the form the plugin itself asks for, the right command is blocked once with a lesson that names that same command. That costs a turn, may push Claude off the right command, and a harness that counts denies as failed commands (as `e2e/` does) scores it a failure.
- **Fix:** in `_named_failure`, prefer the session candidates (walk the ledger failures first, then the candidates, or take `fixed` from any matching candidate). Also, in `_lesson_before`, never deny a command whose main command appears in the lesson text, or that equals the kept fix. Behaviour test: the sequence above with `--failed`, then `pre-tool-use` of the fix in a new session gives no deny.
- **Blocks:** yes. A one-line ordering fix, on the main job-4 path.

#### N2. `until`, `instead of` and `for now` decisions with "here", "in this …", a file name or "until … done/works" now get nothing (blocks)

- **Where:** `solution/lib/nsit/signals.py:24-39` (`_TASK`, used by `_decides`). `here` and `in this` match any sentence. The `until (the \w+|it|…) … (done|works|finish…|fixed|…)` branch matches ordinary end conditions. A file-name branch matches `billing.py` and `config.ts`. These sentences are not decisions, so they get no nudge, and since none is strong, no Stop gate.
- **Reproduction** (`i2b.py`, NEW vs BASE, `(nudge, stop)`):

  | Prompt | NEW | BASE |
  |---|---|---|
  | Keep the feature flag off until the migration is done. | `-`, `-` | nudge, STOP |
  | Use the staging DB until the new cluster works. | `-`, `-` | nudge, STOP |
  | Don't touch billing.py until the audit is finished. | `-`, `-` | nudge, STOP |
  | Use pnpm instead of npm here. | `-`, `-` | nudge, STOP |
  | Use Vitest instead of Jest in this project. | `-`, `-` | nudge, STOP |
  | In this repo, use tabs instead of spaces. | `-`, `-` | nudge, STOP |
  | Use config.ts instead of .env files. | `-`, `-` | nudge, STOP |
  | Keep the debug flag on until the release ships. | nudge, `-` | nudge, STOP |
  | Until the PR is merged, keep the old API. | nudge, `-` | nudge, STOP |

- **Impact:** "until X is done" is the natural way to say a rule that ends (job 2), and "use A instead of B here" is a plain preference (job 1). Only the session-start protocol now asks Claude to record these. No real-Claude run after `a824872` covers `remember` or `ends-by-itself` (N6). REVIEW-10 I2 asked to stop *arming the Stop gate* on task prompts. It did not ask to remove the nudge from decisions.
- **Fix:** narrow `_TASK`. Drop bare `here` and `in this` (keep `this function/file/loop/…`). Limit the `until` branch to test and build subjects (`until (the )?(tests?|build|ci|it|they|everything) … (pass|green|compiles?|builds?)`). Drop the file-name branch, or apply it only when the sentence has no "keep / use / don't / leave / pin / skip" order. Add the nine rows above as positive tests next to the six negatives.
- **Blocks:** yes. A cheap regex change that undoes a regression on two scored jobs. After it, re-run `remember` and `ends-by-itself` (N6).

#### N3. Said-in-words redaction removes ordinary words from rule text, and fires inside words (fix if time allows)

- **Where:** `solution/lib/nsit/redact.py:10-12,58`. `_SAID_VALUE` uses `_SECRET_WORD`, which has no leading word boundary and allows a `[\w.-]{0,80}?` suffix, followed by `is/are/was/were` and one token. It runs on every persisted string, including the rule text, `--why` and lessons.
- **Reproduction** (`prose.py`, then `cli_prose.py` through `nsit remember`):

  | Input | Output |
  |---|---|
  | `the token is valid` | `the token is [redacted]` |
  | `the secret is out` | `the secret is [redacted]` |
  | `The secret is that nobody reads the docs.` | `The secret is [redacted] nobody reads the docs.` |
  | `The access key was revoked.` | `The access key was [redacted]` (the full stop goes too) |
  | `The tokenizer is slow on long files.` | `The tokenizer is [redacted] on long files.` |
  | `Our secretary is on leave until Friday.` | `Our secretary is [redacted] leave until Friday.` |
  | `Token is null when the user logs out` | `Token is [redacted] when the user logs out` |
  | `The api key: rotate monthly` | `The api key: [redacted] monthly` (the space in `api[ _-]?key` widened `_KEY_VALUE` too) |

  Through the CLI, `nsit remember 'Passwords are hashed with bcrypt; never store them in plain text.' --why …` is kept as `- Passwords are [redacted] with bcrypt; never store them in plain text.` with the notice `Something that looked like a secret was replaced …`. The same happens to `The API token is [redacted] for one hour, …` and `Secrets are [redacted] by CI; …`. `--when-prompt 'token is expired'` is refused with exit 2, `This pattern looks like it holds a secret`.
- **What it does, in short:** after a secret word and `is/are/was/were` (or `:`/`=`), exactly one following token becomes `[redacted]`, whatever that token is. The meaning is lost whenever that token is the verb or adjective of the sentence. `docs/decisions.md` D13 names only "the token is invalid", but the effect covers every security-themed rule, plus substrings.
- **Impact:** the "careful read" sees a rule whose meaning is gone. Secret safety is intact, and that trade-off (I1) is deliberate.
- **Fix:** require `\b…\b` around the secret word in `_SAID_VALUE` (no suffix: `password(s)?|token(s)?|…`). Do not redact a value that is a lowercase dictionary-like word (alphabetic only, and either in a short stop list such as `valid, invalid, expired, required, stored, hashed, revoked, rotated, null, empty, missing, set, in, on, out, that, the, a, not` or ending in `-ed/-ing/-ly/-able`). Keep redacting anything with a digit, an upper case letter after the first character, a symbol, or quotes. Keep the I1 test, and add the rows above as "kept as is" tests.
- **Blocks:** no, but it is worth the half hour.

### Minor

#### N4. I1 residual: other wordings of a password in words are still kept

- **Where:** `solution/lib/nsit/redact.py:58`.
- **Reproduction** (`i1.py`, prompt `From now on: <form>`, then `remember` with no `--quote`): kept raw for `use password <v>`, `the password for staging <v>`, `password -> <v>`, `the password, <v>`, `login with <v> as the password`, and the second value in `tokens were <v>, <v>`.
- **Impact:** less natural phrasings than the I1 case. Each would still keep a secret and score 0.
- **Fix:** also take `password <v>` when `<v>` has a digit or mixed case, and keep redacting after a comma inside the same clause. Accept that a regex cannot be complete.
- **Blocks:** no.

#### N5. A detached HEAD at the branch tip ends a `merged:` rule made on that branch, for good

- **Where:** `solution/lib/nsit/conditions.py:194,204-205` (`made_here`). `repo.branch` is `None` when HEAD is detached, so it is not "the branch itself", and the tip is an ancestor of HEAD.
- **Reproduction** (`i3.py`): on `feat/x` with a commit, `remember … --until merged:feat/x`, then `git checkout --detach feat/x` gives `met (branch feat/x (…) is merged into HEAD)`. BASE gives `not met`. The rule's status becomes `ended`. A rebase that stops on a conflict does **not** trigger it (`i3b.py`: still `active` after `rebase --abort`), because HEAD is then on `main`'s tip.
- **Impact:** inspecting the branch tip detached (`git checkout <sha>`, some PR-checkout tools, `bisect` landing on the tip) ends the rule early.
- **Fix:** take the `made_here` path only when HEAD is on a named branch (`repo.branch` is not None).
- **Blocks:** no.

#### N6. Real-Claude evidence is missing for the scenarios the signal and redaction changes touch

- **Where:** `e2e/results/2026-12-08-{remember,ends-by-itself,only-where,clean,blocked,stale}.md` (all at `26e004f`).
- **Also:** `learn` 5/6 (S1 never ran the tests in UTC) and `long-run` 29/31 (#26/#27: L6's first command is the exact command that failed in L5). The remediation suspects the harness counts the lesson gate's deny as a failed command, but kept no logs to confirm it.
- **Fix:** after N1/N2, run `e2e/run.py remember ends-by-itself learn long-run`. Consider having the harness record a plugin deny separately from a failed command.
- **Blocks:** no (code-wise).

#### N7. Stop-gate false positives that remain (residual of I2)

- `You always break the build when you touch this.` and `We never got the email from the API.` still arm the Stop gate, through `_ORDER` after `we`/`you`. So do `No more than 3 retries in this loop please.` (`no more`) and `Implement caching; we decided on Redis last week.`, though the last is arguably a decision. All armed it in BASE too.
- **Fix:** in `_ORDER`, exclude past-tense verbs after `never` (`got|did|had|…`) and `break|forget` complaints, and drop `no more` when followed by `than`.
- **Blocks:** no.

### Checked and clean

- **Lesson gate on related commands** (`relfp.py`, lesson from `npm test` with fix `npm run test:ci`):
  - denied, correctly: `npm test -- --grep hours`;
  - not denied: `git commit -m 'test: add cases'`, `ls test/`, `cat test/a.test.js`, `grep -rn test src`, `npm install`, `mkdir -p test`, `npx jest`, `node --test`, `rm test/old.test.js`, `echo test`, `npm run lint`.

  No false positives outside N1.
- **Guard** (`guard.py:80`): the new `startswith("NSIT_SESSION_ID=")` matches `with_context`'s output exactly, including an empty session id (`NSIT_SESSION_ID='' …`).
- **M1 truncation:** only the first 20,000 characters are tokenised. A masked-failure tail beyond that is not seen, which is acceptable.
- **Redaction cost** (`perf.py`, 1 MB adversarial inputs: many `://`, a long scheme run, `password is` ×90k, `token` ×170k, colon runs): 0.21–0.62 s on 3.14 and 0.28–0.79 s on 3.9. Linear.
- **Python 3.9:** all 37 modules compile on 3.9.6. The added lines contain no 3.10+ constructs, and every changed `.py` has `from __future__ import annotations`.
- **Hook robustness** (`robust.py`): 6 events × 8 payloads on both Pythons, 96 runs. Payloads: empty, invalid JSON, array, `{}`, wrong types, non-UTF-8, the `password is valid` prompt, and a 1.2 MB prompt with 300 KB command and 500 KB output. 0 bad: rc 0, valid JSON or nothing, empty stderr. 30 errors went to `errors.log`. `HOME` pointed at an empty temp folder, which stayed empty. The project files have 0 `./check` regex hits.

## Checks asked for

```
TMPDIR=$(mktemp -d) scripts/test
  == Python 3.9.6 (/usr/bin/python3)          Ran 451 tests in 341.860s  OK
  == Python 3.14.2 (/opt/homebrew/bin/python3) Ran 451 tests in 156.641s  OK
  == shellcheck solution/bin/nsit             (clean)
  == claude plugin validate solution          (passed)
  rc=0

./check
  PASS your plugin is valid · PASS 76 files besides plugin.json · PASS README.md: 142 lines
  PASS .worklog/: 34 entries · PASS no secrets: 176 files looked at · PASS .worklog/ holds nothing private
  All good.  rc=0

claude plugin validate .         ✔ Validation passed  rc=0
claude plugin validate solution  ✔ Validation passed  rc=0 (one directory warning: ICON_MISSING, not an error)
git diff --check 2202e05..887e372   (no output)  rc=0
```

## Final verdict

**Ship after N1 and N2.** Both are small, local changes: the candidate order in `_named_failure`, and a narrower `_TASK` regex. Each needs one behaviour test. Both undo regressions the remediation brought into jobs 4, 1 and 2. Fix N3 too if there is half an hour: it keeps security-themed rules readable without giving back I1. Then re-run the `remember`, `ends-by-itself`, `learn` and `long-run` e2e scenarios (N6). N4, N5, N7 and M5 can wait.
