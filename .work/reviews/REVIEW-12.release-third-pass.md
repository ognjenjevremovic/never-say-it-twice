# REVIEW-12: third pass of the release review

- Branch: `review/release-3`, equal to `main` at `5f3563a` (Merge `fix/release-review`, REVIEW-11 remediation).
- Scope: every REVIEW-11 finding (N1–N7) reproduced against the current code, plus regressions in the remediation diff `b537ef7..5f3563a` only (18 files, +398/−29; code in `failures.py`, `related.py`, `redact.py`, `signals.py`, `conditions.py`).
- Reviewer: Claude, cold and read-only (no code changed). Date: 2026-12-08.
- Method: throwaway git projects under `<tmp>/r12/work`, driven through `solution/bin/nsit` and `nsit hook <event>` with a small harness (`<tmp>/r12/h.py`). For comparison, the pre-remediation plugin was unpacked with `git archive b537ef7 solution` into `<tmp>/r12/base` and run with the same scripts (`BASE` below). The signal and redaction tables also call `signals.read` and `redact.redact` from both trees directly, and selected rows were confirmed through the hooks.

## Verdict

**Do not ship as is; ship after one small fix (P1). P2 should go in too: it is a one-line change.**

All seven REVIEW-11 findings reproduce as fixed. N6 is only partly fixed: `long-run`, `only-where` and `stale` were not re-run. The suite (460 tests) passes on Python 3.9.6 and 3.14.2. `./check` and `git diff --check` are clean. Every hook exits 0 with valid JSON or nothing on 108 odd inputs.

The remediation brings in two regressions on scored paths:

- **P1:** the N3 fix turned redaction from "redact unless it is prose" into "redact only if it looks like a credential". The REVIEW-10 I1 prompt with a dictionary-word password (`the database password is swordfish`, `SummerTime`, `Letmein`) is now **kept raw in the rule file, the ledger and the session state**. BASE redacted all three. Two of the three are not even inside the documented trade-off ("a plain lowercase word").
- **P2:** the N1 belt-and-braces check `names_a_new_word` lets through *any* command that carries a word the lesson's text mentions, **even when a kept fix says the command does not follow it**. With the lesson "Run the date tests with TZ=UTC pnpm test.", the next session's `pnpm test date` is allowed. Without the word `date` in the lesson, it is denied.

## REVIEW-11 findings, reproduced

| # | Finding | Status | Command (script in `<tmp>/r12/`) | Evidence |
|---|---|---|---|---|
| N1 | `learn --failed` drops the fix; the gate denies the fix | **Fixed** (side effect: P2) | `n1.py`: `package.json` with `test`/`test:ci`; `post-tool-use-failure` `npm test` (`# fail 1`); `post-tool-use` `npm run test:ci`; `stop`; `nsit learn 'Run the tests with npm run test:ci.' --why 'npm test fails outside UTC' --failed 'npm test'`; `pre-tool-use` in session `s2` | NEW source: `{…, 'command': 'npm test', 'error': '# fail 1', 'fixed': 'npm run test:ci'}`. `npm run test:ci` → allow, `npm run test:ci -- --reporter dot` → allow, `npm test -- --grep hours` → **deny**. BASE: no `fixed`, and `npm run test:ci` → **deny**. The Stop gate text is the same on both sides and still names `--failed 'npm test'`. |
| N2 | `until`/`instead of` decisions with a place or end get nothing | **Fixed** | `sig.py` (both trees), `sighook.py` (hooks) | All nine REVIEW-11 rows now get the nudge (BASE: 7 of 9 got nothing). Through the hooks: `Keep the feature flag off until the migration is done.`, `Use pnpm instead of npm here.`, `Use Vitest instead of Jest in this project.` → `nudge`, no Stop (BASE: `-`, `-`). They do not arm the Stop gate, which matches REVIEW-11's proposed fix (narrow `_TASK`, so nudge only). |
| N3 | Said-in-words redaction removes prose words, fires inside words | **Fixed** (regression: P1) | `red.py` | All eleven REVIEW-11 rows are kept as is: `the token is valid`, `The access key was revoked.`, `The tokenizer is slow on long files.`, `Our secretary is on leave until Friday.`, `The api key: rotate monthly`, `Passwords are hashed with bcrypt; …`, `The API token is valid for one hour, …`, `Secrets are injected by CI; …` and the rest. BASE redacted the word after the key in each one. |
| N4 | Other wordings of a password kept | **Fixed** | `red.py` (`V` a 10-char mixed value built at runtime) | Now redacted: `use password V`, `the password for staging V`, `password -> V`, `the password, V`, `login with V as the password`, both values in `tokens were V, Vx`. BASE kept all six (the second value of the list too). |
| N5 | Detached HEAD at the branch tip ends a `merged:` rule | **Fixed** | `n5.py` | `git checkout --detach feat/x` → `not met` (BASE: `met`). Then `checkout main && merge feat/x` (ff) → `met`. no-ff → `met`. Switch to `main` without merging → `not met`. Accepted consequence, as documented in D5: after a real ff merge, a detached HEAD on `main` reads `not met` until a branch is checked out again (BASE: `met`). |
| N6 | Real-Claude evidence missing for the changed scenarios | **Partly fixed** | `grep -HE 'Result:\|Plugin:' e2e/results/*.md`; `git log 1274dbc..5f3563a -- solution/` (empty) | At `1274dbc`, the last `solution/` commit: `remember` 10/10, `ends-by-itself` 9/9, `learn` **6/6** (was 5/6), `clean` 7/7, `blocked` 8/8. Not re-run: `long-run` (29/31 at `9e8f3b4`), `only-where` and `stale` (both `26e004f`). |
| N7 | Complaints and `no more than` arm the Stop gate | **Fixed for the reported rows** | `sig.py`, `sighook.py` | `You always break the build …`, `We never got the email …`, `No more than 3 retries …` → `nudge`, no Stop (BASE: Stop). `You always forget the semicolon.` → no Stop. These still arm it, as in BASE: `You never listen.`, `We always ran it by hand before.` (irregular past not in the list), `You always miss the edge case.`, and `we decided on Redis last week` (accepted in D9 and README). |

## New findings

### Critical

None.

### Important

#### P1. Redaction keeps a dictionary-word password said in words, the exact REVIEW-10 I1 scenario (blocks)

- **Where:** `solution/lib/nsit/redact.py:77-86` (`_credential`), used by `_redact_said` (`:95-106`) for the `is/are/was/were`, `:` and `=` wordings. A value is redacted only if it is quoted, has a digit or a symbol, is 12+ characters of mixed case, or is a 20+ character hyphenated phrase. Anything else after `the password is` is kept.
- **Reproduction** (`miss.py`): prompt `From now on always use this for deploys: the database password is <v> because staging needs it` → `nsit hook user-prompt-submit`; then `nsit remember 'Deploy with the staging DB.' --why 'reason not given'` (no `--quote`, so the prompt becomes the default quote). Files that contain the raw value:

  | `<v>` | NEW | BASE |
  |---|---|---|
  | `swordfish` | `.claude/rules/never-say-it-twice.md`, `memory.json`, `state/sessions/s1.json` | none |
  | `SummerTime` | same three files | none |
  | `Letmein` | same three files | none |
  | `hunter2` | none | none |
  | `Zq7pT2mK9x` | none | none |

  Through `redact()` directly: `the password is correcthorsebatterystaple` and `the api key is abc` are kept too (BASE: redacted).
- **Impact:** REVIEW-10 I1 blocked because a kept secret is a way to score 0. A dictionary word is the most common value a person or a test script says as a password (`swordfish`, `letmein`, `SummerTime`), and that case is back. D13 accepts "a plain lowercase word said as a password", but `SummerTime` and `Letmein` are mixed case. The real rule is "anything under 12 letters with no digit or symbol", which D13 and the README do not say.
- **Fix:** use the credential test only for the weak wordings (plain space, comma, `->`, `=>`, a qualifier). After an explicit `is/are/was/were`, `:` or `=`, go back to "redact unless it is prose". Keep the value when it is alphabetic and either in a short stop list (`valid, invalid, expired, required, missing, set, null, empty, out, in, on, at, that, the, a, an, not, never, only, still, also, always, rotated, stored, …`) or ends in `-ed`, `-ing`, `-ly`, `-able`, `-ible`, `-ive` or `-ful`. Every N3 row still passes under this rule: `valid`, `out`, `that`, `revoked`, `null`, `hashed`, `injected` and `at` are prose. For `The api key: rotate monthly`, add `rotate` to the list or keep the credential test for `:`. Behaviour test: the I1 prompt with `swordfish`, `SummerTime` and `Letmein` leaves no file with the raw value. Keep the N3 rows as "kept as is" tests.
- **Blocks:** yes. It is the I1 path, which blocked before. The fix is a stop list and one branch in `_redact_said`.

#### P2. A word that the lesson text mentions exempts a command from the lesson gate, even against a kept fix (fix before hand-in)

- **Where:** `solution/lib/nsit/features/failures.py:97-99` and `solution/lib/nsit/related.py:179-185` (`names_a_new_word`). The new condition is `and not names_a_new_word(failed, command, rule text)`, checked for every lesson. It also applies when a `fixed` is kept and `follows_fix` has just said the command does not follow it. Any word of the command that the failed command lacks counts, flags and runner words aside: prose words such as `date`, `hours`, `suite` and `db`, and file paths, all count.
- **Reproduction** (`gate.py`, `gate2.py`; failure → fix → `learn --failed` → `pre-tool-use` in a new session; the fix is kept in every case):

  | Failed → fix | Lesson text | Command | NEW |
  |---|---|---|---|
  | `pnpm test` → `TZ=UTC pnpm test` | `Run the tests with TZ=UTC pnpm test.` | `pnpm test date` | **deny** |
  | same | `Run the date tests with TZ=UTC pnpm test.` | `pnpm test date` | **allow** |
  | `pytest` → `pytest -p no:randomly` | `… tests/test_db.py depends on test order.` | `pytest tests/test_db.py` | allow |
  | `npm test` → `npm run test:ci` | `… the hours suite fails outside UTC.` | `npm test -- --grep hours` | allow |
  | `make build` → `make build CC=clang` | `… gcc fails on src/vec.c.` | `make build src/vec.c` | allow |
  | `cargo test` → `cargo test -- --test-threads=1` | `… the db tests share a file.` | `cargo test db` | allow |

  None of the allowed commands follows the fix, so each one fails again. The exact failed command (`pnpm test`, `cargo test`) is still denied through the same-key path.
- **Impact:** a lesson naturally names what failed (the test, the file, the suite), and the next command Claude tries is often exactly that narrowed run. D10's "a lesson comes before a related command too" is skipped in that case, on job 4. The check was only needed when no fix is kept: N1 is now fixed by the candidate order, so the session's own fix is kept and `follows_fix` already allows it.
- **Fix:** apply `names_a_new_word` only when the lesson has no `fixed`: `not (fixed and follows_fix(…)) and not (not fixed and names_a_new_word(…))`. Behaviour test: the second row above gives `deny`. The existing test `test_a_command_the_lesson_names_is_never_denied_even_without_a_kept_fix` keeps passing, because that lesson has no fix.
- **Blocks:** no. The lesson is still loaded and the exact command is still denied, but it is a one-line change on the job-4 path. Do it with P1.

### Minor

#### P3. The plain-space wording redacts names that only follow a secret word, and merges different failed commands into one

- **Where:** `solution/lib/nsit/redact.py:96-101`. After a bare space, any unquoted word of 6+ characters with a letter and a digit is redacted.
- **Reproduction** (`red.py`, `kube.py`): `kubectl get secret app1-tls -o yaml` → `kubectl get secret [redacted] -o yaml`. `Use token v1beta1 endpoints only.` → `Use token [redacted] endpoints only.` `the password field1 must be hidden` → `the password [redacted] must be hidden`. BASE kept all three. Because `command_key` hashes the redacted command, a lesson learned from `kubectl get secret app1-tls -o yaml` then denies `kubectl get secret billing2-db -o yaml` in a new session with `This command failed here before (Error from server (NotFound))`. That is a different command. BASE denied it as `A related command failed here before (…app1-tls…)`, which is correct.
- **Impact:** a misleading deny message and a lost resource name. No secret is involved and no wrong command is let through.
- **Fix:** in the plain-space wording, also require mixed case or 12+ characters, or skip it when the secret word comes after a command word such as `get`, `create`, `describe` or `delete`. Accept that a regex cannot be complete.
- **Blocks:** no.

#### P4. `names_a_new_word` is linear in lessons times command words, with a regex compiled per word

- **Where:** `solution/lib/nsit/related.py:183-185`. For each related lesson, every new word of the command builds its own regex and searches the lesson text with it. The pattern cache holds 512 entries, so with thousands of words every pattern is compiled again.
- **Reproduction** (`hooks2.py`, `hooks3.py`, Python 3.9.6): `pre-tool-use` with a 100 KB command `npm test w0 w1 … w19999` against lessons whose texts name some `w…` words. 30 lessons: NEW 2.1 s, BASE 0.30 s. 100 lessons: NEW **6.3 s**, BASE 0.30 s (3.14: 2.8 s). The hook timeout is 10 s. A small command takes 0.22 s on both sides. When nothing in the text matches, the first lesson denies and the hook takes 0.48 s.
- **Impact:** an extreme input (a 100 KB command and 100 failure lessons). Still rc 0 with valid JSON, but slow.
- **Fix:** tokenise the lesson text once into a lowercase word set and intersect it with the new words. P2's fix also limits the check to lessons with no fix.
- **Blocks:** no.

### Checked and clean

- **Stop gate on strong decisions** (`sig.py`): the 18 realistic strong rows still arm it on both sides (`From now on …`, `We decided …`, `Never run git push …`, `Always use pnpm …`, `Don't ever …`, `No more console.log …`, `Stop using …`, `Remember to …`, `We always deploy …`, `You should never …`, and `-ed` verbs on the allow list: `Never seed …`, `Always embed …`, `Never proceed …`, `Always need …`). The `-ed` exclusion also drops rare verbs that are not on the allow list (`Always shed …`, `Always shred …`, `Always red-team …`, `Never wed …`). These now get the nudge only. Too rare to file.
- **Nudge on task prompts:** with `here`, `in this`, `this file/test/component` and file names no longer counted as task sentences, some task prompts get the nudge again (`Use map instead of a for loop here.`, `Edit this file instead of creating a new one.`, `Rename foo.py to bar.py for now.`, `Wait until the build finishes, then deploy.`). D9 documents this. Only the nudge fires, never the Stop gate, so none of them costs a turn. The six REVIEW-10 task prompts arm the Stop gate 0/6.
- **Redaction residue (not regressions):** `The token is 32 bytes.` and `Secrets are base64-encoded …` still lose a word, as in BASE. `Tokens: use OAuth2 …` and `Secret: keep it …` lose a word through `_KEY_VALUE`, also unchanged. `password is 'V'` now drops the quotes (`password is [redacted]`), which is cosmetic. Error texts are kept: `SyntaxError: Unexpected token '<'`, `Unexpected token in JSON at position 1234`, `Unexpected token u2028 in JSON …`.
- **Redaction and signal cost** (`perf.py`, 100 KB adversarial inputs: `password is x1 ` repeated, `the password for a `, `x1 as the password `, `tokens were a1, `, long `, and a1` and ` and and` lists, `secret->`, `token:=`, random text): redact ≤ 0.070 s on 3.9 (BASE ≤ 0.035 s) and ≤ 0.054 s on 3.14. `signals.read` ≤ 0.031 s. Linear.
- **Hooks with 100 KB inputs and 30 lessons** (`hooks.py`): `post-tool-use` 0.37 s, `post-tool-use-failure` 0.30 s, `user-prompt-submit` 0.23–0.26 s, `stop` 0.22 s, `session-start` 0.24 s on 3.9. `pre-tool-use`: see P4. All rc 0, valid JSON, empty stderr, no `errors.log`.
- **Hook robustness** (`robust.py`): 6 events × 9 payloads × 2 Pythons = 108 runs, 0 bad. Payloads: empty, invalid JSON, array, `{}`, wrong types, non-UTF-8, a prompt with every new said-in-words wording, a failure with `password -> V` in the error, and a 120 KB command with 300 KB output. Every run: rc 0, valid JSON object or nothing, empty stderr. 18 errors per Python went to `errors.log`. `HOME` was an empty temp folder and stayed empty.
- **`merged:` endings:** see N5. The added `bool(repo.branch)` only narrows `made_here`. The tip path and the merge-subject path are unchanged.
- **Python 3.9:** every changed `.py` parses with `ast.parse(feature_version=(3, 9))` on 3.9.6 and has `from __future__ import annotations` (after the docstring in `conditions.py` and `failures.py`). The added lines have no 3.10+ constructs (`match`, `X | None` at runtime, `removeprefix`, `zip(strict=)`).

## Checks asked for

```
TMPDIR=$(mktemp -d) scripts/test
  == Python 3.9.6 (/usr/bin/python3)           Ran 460 tests in 370.268s  OK
  == Python 3.14.2 (/opt/homebrew/bin/python3)  Ran 460 tests in 172.778s  OK
  == shellcheck solution/bin/nsit             (clean)
  == claude plugin validate solution          (passed)
  rc=0

./check
  PASS your plugin is valid · PASS 76 files besides plugin.json · PASS README.md: 142 lines
  PASS .worklog/: 36 entries · PASS no secrets: 179 files looked at · PASS .worklog/ holds nothing private
  All good.  rc=0

git diff --check b537ef7..5f3563a   (no output)  rc=0
```

## Final verdict

**Ship after P1, and do P2 alongside it.** P1 brings back the REVIEW-10 I1 failure for dictionary-word passwords, which is a way to score 0. The fix is a prose stop list after explicit `is/:/=`, plus one behaviour test. P2 is one condition in `_lesson_before` and one test. After that, re-run the `learn` and `remember` e2e scenarios, and `long-run` if budget allows: it is still at `9e8f3b4`. P3, P4 and the N7 residue can wait.
