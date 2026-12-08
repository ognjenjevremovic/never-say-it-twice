# REVIEW-05: Learn from what went wrong (ISSUE-05)

- Branch: `feat/05-failures`, range `95fe493..HEAD`.
- ISSUE-05 commits (first parent): `5af8f1a`, `7df8857`, `766275d`, `fd878dc`, `51f35ff`, `29700b5`, worklog `0e0346a`. Merge `316b2c6` brought in the remediated `feat/01-foundation` (`4a4e8e8` … `6c25fdf`). The merge does not touch `features/failures.py` or `related.py`. ISSUE-01 code is in scope only where this feature depends on it.
- Read first: the issue, PRD-01, the design record (Q10, Q14), harness facts (S5), REVIEW-01 and ISSUE-07 (which reads the state this issue writes).
- Review type: read-only and cold. No code or tests were changed.

## Production-readiness verdict

**Not ready to merge, but close.** The feature is small, readable and matches the issue's required details almost word for word. Every hook I fed odd input to exited 0 with valid or empty output. No secret I tried survived into the session state, the ledger or the rule file. The relatedness function is public and table-tested (18 rows). Both Pythons pass.

Two defects block approval:

1. `./check`, the hand-in gate, now **FAILs "no secrets"** on the new `tests/test_failures.py` (I1).
2. The session-start notice for a repeated failure is meant to end once Claude learns the lesson. In the normal flow it never ends: the notice appears in a new session, where nothing has failed yet, so `nsit learn` stores a chat lesson that does not match the failed command (I2).

A third Important defect, false pairings from shell operators (I3), does not block this merge. It should be fixed before ISSUE-07 turns pending lessons into Stop-gate blocks.

## Acceptance-criterion matrix

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Relatedness table tests (≥ 12 cases), including the six listed | **Satisfied** | `tests/test_relatedness.py:11-30`: 18 rows, including all six from the issue, and they pass. `related()` is public at `solution/lib/nsit/related.py:72`. The table has no compound commands (`&&`, `\|`, `2>&1`), which is where it goes wrong (I3). |
| 2 | A failure with a secret in the command or error leaves no secret in state or the ledger | **Satisfied** | `tests/test_failures.py:108-118` checks every written file against the token, the password and `./check`'s patterns. By hand I also tried a PEM block in the error, a bare base64 key line, `AWS_SECRET_ACCESS_KEY=…`, and a heredoc writing a private key in the command. All were `[redacted]` and none of them appeared under `.claude/`. Redaction runs before the cap (`failures.py:19-21`). The test file itself trips `./check` (I1). |
| 3 | Fail, then related success → pending lesson; `nsit learn` with that session records a lesson whose source is the failure, renders under "Learned from failures", clears the pending lesson | **Satisfied** | `failures.py:116-143`, `:174-202`; `render.py:70-71`. `tests/test_failures.py:122-130`, `:166-181`, `:207-222` (end to end through the approved, rewritten command). |
| 4 | A repeat of the lesson's failed command is denied once per session with the lesson, allowed on the second try | **Satisfied** | `failures.py:61-74`; `tests/test_failures.py:239-247`. The reason text matches the issue exactly. Commands over 200 characters can match the wrong lesson (M1). |
| 5 | Two sessions failing on the same command with no lesson → session-start notice; after `nsit learn` it stops | **Partial** | `failures.py:149-161`; `tests/test_failures.py:275-284`. The test calls `learn` inside the session where the failure is still pending. In the flow the notice sets up (a new session reads the notice, then learns), the notice never stops (I2). |
| 6 | `scripts/test` passes on both Pythons | **Satisfied** | Ran it: 112 tests OK on 3.9.6 (`/usr/bin/python3`) and on 3.14.2, and shellcheck and validate inside it pass. No `ResourceWarning`s this time. |

Required details, also checked:
- `PostToolUseFailure`: Bash only; skips `nsit` (bare and rewritten) and `is_interrupt: true` ✔ (`failures.py:35-42`, `:77-80`).
- Signature: first non-empty line after `Exit code N` (or the first line), trimmed, ≤ 160, redacted ✔ (`:24-32`).
- Command: redacted, ≤ 200 ✔.
- `pending_failures`: `{command, signature, at}`, ≤ 10 ✔.
- Ledger upsert by (whitespace-normalised command, signature): `count`, `sessions` ≤ 10, `last`, list ≤ 50 with the oldest dropped ✔ (`:97-113`).
- `Known: lesson rN: …` only when a lesson covers the command ✔.
- Trivial set, runner set, flag, assignment and basename handling exactly as listed ✔ (`related.py:7-15`, `:60-69`).
- `pending_lessons: [{failed, signature, fixed}]`, and the failure is removed from `pending_failures` ✔.
- `learn`: `kind: lesson`; `by` defaults to `Claude (learned from a failed command)`; source is the newest pending lesson, else the newest pending failure, else chat; clears `pending_lessons` ✔.
- Notice: `count ≥ 2`, ≥ 2 sessions, no matching lesson, at most 3, the issue's wording ✔.
- Python 3.9: `from __future__ import annotations` everywhere; no `match` and no 3.10+ APIs ✔.

## Findings

### Critical

None.

### Important

#### I1. `./check` FAILs "no secrets" on `tests/test_failures.py`
- **Where:** `tests/test_failures.py:110`: an f-string holding a postgres URL whose user `admin`, the `{PASSWORD_VALUE}` placeholder and `@db:5432` are written as one literal.
- **Violates:** CLAUDE.md ("`./check` before hand-in"). Harness facts: a secret found by the scan scores the entry 0. The file's own comment at line 9 ("Built at runtime so this file never matches ./check's secret scan") shows the intent.
- **Failure scenario:** `./check` → `FAIL  no secrets: tests/test_failures.py`. The literal source text `admin:{PASSWORD_VALUE}@` matches the credentials-in-URL pattern `[a-z][a-z0-9+.-]*://[^/[:space:]:@]+:[^/[:space:]@]+@`. The token on line 10 was split on purpose; the URL was not.
- **Impact:** the hand-in check fails, and a scorer's scan flags the repository. This is new on this branch; the file did not exist at `95fe493`.
- **Recommended correction:** build the URL at runtime as well, e.g. `"postgres://admin" + ":" + PASSWORD_VALUE + "@db:5432"`. Then rerun `./check`: only the expected README FAIL should remain.
- **Blocks approval:** yes. It is a one-line fix.

#### I2. The repeated-failure notice never stops when Claude learns in the session that shows it
- **Where:** `solution/lib/nsit/features/failures.py:174-187` (with no pending failure the source is `{type: "chat"}`) and `:152-156` (the notice is suppressed only by a lesson whose `source.command` matches).
- **Violates:** acceptance criterion 5 ("after `nsit learn` it stops"); user story 21; design record Q10.
- **Failure scenario:**
  ```sh
  # helper functions fail/start as in "Manual evidence" below
  fail s1 'npm test' $'Exit code 1\nnpm ERR! missing script: test'
  fail s2 'npm test' $'Exit code 1\nnpm ERR! missing script: test'
  start s3      # notice: `npm test` failed in 2 sessions … record it with nsit learn.
  NSIT_SESSION_ID=s3 NSIT_PROJECT_DIR="$P" nsit learn 'Run tests with pnpm test' --why 'npm has no test script'
  # -> r1 kept with source {"type":"chat","session":"s3"}
  start s4      # the same notice again, and in every later session
  ```
  Reproduced. The notice is shown at session start, before anything in that session has failed, so in its own flow `pending_failures` is empty and the lesson cannot point at the command. The test passes only because it learns inside `s2`, where the failure is still pending.
- **Impact:** the notice asks for a lesson, Claude records one, and the notice comes back in every session after that. Ledger failures never age out unless 50 newer ones push them out. Claude learns that the plugin's notices cannot be acted on, and duplicate lessons pile up as it keeps trying.
- **Recommended correction (needs the design owner):** let `learn` name the failed command, e.g. `nsit learn '…' --why '…' --failed '<command>'`. Store it as `source.command` and take `error` from the matching ledger failure. Say so in the notice ("record it with nsit learn … --failed '<command>'"). Alternatively, when the session has no pending failure, `learn` could match the lesson text against the ledger failures shown at this session's start. That needs the notice to store which failures it showed in session state. Add a test that learns in a third session.
- **Blocks approval:** yes. A criterion is only met in a flow the notice itself does not lead to.

#### I3. Shell operators and pipeline tails count as shared "significant tokens", so unrelated commands pair up
- **Where:** `solution/lib/nsit/related.py:60-69` and `:72-82`. The whole Bash command is one word list. `2>&1`, `|`, `&&`, `>`, `out.log`, and the words of every chained segment (`tail`, `echo`, `ok`) are kept as tokens. Only the first word of the whole command is checked against the trivial set.
- **Violates:** design record Q10 ("shares the project-specific word"); the issue's intent ("`npm test` / `pnpm lint` → no"). Reading "split on spaces" literally allows it, but the issue never meant shell syntax to count as a shared word.
- **Failure scenario:**
  ```sh
  fail s1 'npm test 2>&1 | tail -20' $'Exit code 1\nnpm ERR! missing script: test'
  work s1 'cargo clippy 2>&1 | tail -20'
  # state: pending_lessons = [{"failed":"npm test 2>&1 | tail -20", …, "fixed":"cargo clippy 2>&1 | tail -20"}]
  ```
  Also `related()` returns True for `npm test > out.log` / `make lint > out.log` and for `npm test && echo ok` / `go vet && echo ok`. The reverse also happens: `npm test` / `cd app && pnpm test` is False, because `cd` is the first word. Claude Code very often writes `cd <dir> && …` and `… 2>&1 | tail -N`.
- **Impact:** today, wrong `pending_lessons`, and `nsit learn` then takes the wrong pair as its source. Once ISSUE-07 lands, every turn with a failure followed by any `2>&1 | tail` success ends in a Stop block asking for a lesson that does not exist. Real fixes behind `cd x &&` never pair.
- **Recommended correction:** split the command into segments on `&&`, `||`, `;` and `|` (shlex with `punctuation_chars=True` does this). Drop redirections (`[0-9]*[<>]&?\S*` and their targets). Drop segments whose first word is trivial. Relate on the first non-trivial segment of each command, or on the union of non-trivial segments. Add these rows to the table: the four above, plus `cd app && npm test` / `cd app && pnpm test` → yes.
- **Blocks approval:** no for this merge, since nothing user-visible acts on pending lessons yet. Fix it before ISSUE-07 merges.

#### I4. `nsit learn` attaches the lesson to the newest pending failure even when the lesson is about another command, and that command is then denied with the wrong lesson
- **Where:** `solution/lib/nsit/features/failures.py:180-185`, then `:50-58` / `:61-74`.
- **Violates:** user story 20 (stop a command "that a lesson says fails"). The literal rule in the issue ("from … the newest pending failure") is followed, so this is spec-conformant and needs a design decision.
- **Failure scenario:**
  ```sh
  fail s5 'git push' $'Exit code 1\nrejected: non-fast-forward'
  NSIT_SESSION_ID=s5 nsit learn 'Run tests with pnpm test' --why 'npm has no test script'
  pre s6 'git push'
  # -> deny: "This command failed here before (rejected: non-fast-forward). Lesson r2: Run tests with pnpm test. …"
  ```
  Reproduced. It also happens whenever an unrelated failure comes after the one the lesson is about. That is common: Claude tries a fix, something else fails, and then it records the lesson.
- **Impact:** a later session gets a wrong denial with an irrelevant lesson. The lesson is also rendered as "learned from a failed command" when it was not.
- **Recommended correction:** the `--failed` option from I2 fixes both. Without it, take a pending failure as the source only when it shares a significant token (the `related` tokens) with the lesson's text or why, and otherwise fall back to the newest pending lesson, then chat.
- **Blocks approval:** no (spec-conformant). Decide together with I2.

### Minor

#### M1. The recurrence check compares commands cut at 200 characters, so long commands sharing a prefix match the same lesson
- **Where:** `failures.py:52` (`normalise(clip(command, COMMAND_LIMIT))`) against the stored, already-cut `source.command`.
- **Scenario:** a 200-plus-character `docker run … pnpm run test:unit -- --shard=1/4'` fails and a lesson is learned. Then `… --shard=3/4'` is denied with the shard-1 lesson (reproduced).
- **Fix:** store a hash of the full normalised, redacted command next to the cut text (e.g. `source.command_key`), and compare that.
- **Blocks:** no.

#### M2. A failing command that starts with an `nsit` call is never kept
- **Where:** `related.py:34-42`, used by `failures.py:40`.
- **Scenario:** `nsit list && npm test` fails on `npm test`. `is_plugin_call` sees `nsit` as the first word and the failure is dropped (reproduced: "not kept"). The guard does not approve such a chained call (the person approves it), so the protocol's own advice not to chain makes this rare.
- **Fix:** treat a command as the plugin's own only when it has no `;`, `&&`, `||` or `|` outside quotes, reusing `guard._quoting_is_safe`, or after the segment split from I3.
- **Blocks:** no.

#### M3. The session-state shapes that ISSUE-07 reads are documented only in the issue text
- **Where:** `solution/lib/nsit/state.py:1` (the docstring says only "Per-session scratch"); `failures.py:81-87`, `:135`, `:69-70`.
- **Observation:** the shapes match ISSUE-05 exactly and are stable: `pending_failures: [{command, signature, at}]` (≤ 10, oldest first) and `pending_lessons: [{failed, signature, fixed}]` (≤ 10, oldest first, one per failed command). A third key, `lessons_shown: [rule id]`, is not in the issue. `learn` clears `pending_lessons` only after a successful keep with a session id. ISSUE-07 will rely on all of this, and on "newest last".
- **Fix:** list the session-state keys with their shapes and caps in `docs/decisions.md` (or the `state.py` docstring), including `lessons_shown` and `recorded_turn`.
- **Blocks:** no.

#### M4. `_sentence` is duplicated
- **Where:** `failures.py:45-47` and `render.py:10-12`.
- **Fix:** make the renderer's helper public (`render.sentence`) and use it in both places.
- **Blocks:** no.

### Questions (not defects)

- **Q1. Should the program name count as a significant token?** Under the issue's rules, `git commit -m wip` / `git push`, `cargo test` / `cargo build` and `docker compose up db` / `… up web` are all related, because `git`, `cargo` and `docker` are not runner words. Q10 speaks of "the project-specific word". Should non-runner program names that take subcommands (`git`, `cargo`, `go`, `docker`, `kubectl`, `gh`) be excluded the same way runners are? This interacts with I3 and should be settled before ISSUE-07.
- **Q2. A failure whose error is only `Exit code N` gets the signature `Exit code N`.** That follows the fallback rule. Is it the intended ledger key? It merges every silent failure of a command into one entry, which is probably fine.
- **Q3. Design record wording.** Q14 says "Error text is cut to one short line before redaction". The code picks one line, *redacts* it, then cuts to 160 characters, which is the order REVIEW-01 I1 asked for. Amend Q14's wording to "one line is chosen, redacted, then capped"?
- **Q4 (ISSUE-01 code, affects ISSUE-07).** `session.note_recording` marks a turn as recorded only when the `PostToolUse` event's `tool_input.command` is the guard's *rewritten* form (`guard.recorded_subcommand`). The harness facts (S3) confirm that the rewritten command runs. They do not record whether `PostToolUse` reports the rewritten or the original input. If it reports the original `nsit learn …`, ISSUE-07's "no learn ran this turn" never clears. Worth one e2e check before ISSUE-07.

## Guard and approval (no defect found)

- This branch adds no approval path. `approval.py` only loses its state write (ISSUE-01 M3 remediation). `related.is_plugin_call` is used only to *skip* recording, never to approve, so a wrong answer can at worst drop a failure (M2).
- `guard.recorded_subcommand` only reads the exact rewritten form (`NSIT_SESSION_ID=… NSIT_PROJECT_DIR=… '<own binary>' <recording subcommand>`) and only sets a turn marker after success. It approves nothing.
- `stop_repeat` can only add a `deny`, and deny wins in `merge`, so it cannot widen an approval.

## Test, lint and manual evidence

| Command | Result |
|---|---|
| `scripts/test` | 112 tests OK on Python 3.9.6 and 3.14.2; shellcheck and validate steps pass; `exit 0` |
| `shellcheck solution/bin/nsit` | clean |
| `claude plugin validate solution` | `✔ Validation passed` |
| `git diff --check 95fe493..HEAD` | clean |
| `./check` | `FAIL no secrets: tests/test_failures.py` (I1); `FAIL README.md: still the challenge brief` (expected until the spec is replaced) |

Manual runs went against fresh git projects under `/tmp`, in folders whose names contain spaces. Helpers piped JSON events into `solution/bin/nsit hook <event>` with `CLAUDE_PROJECT_DIR` set.
- **Hook robustness:** no session id, `tool_input` as a string, as `null` or missing, `command` as a list, `error` as an int, `null` or an object, unicode and emoji in command and error, `session_id: "../../etc"` (hashed to `s-…json`, kept inside the state folder), a JSON array, non-JSON and empty stdin. Every run exited 0. Every output was empty or valid JSON, and the bad events went to `errors.log`.
- **Concurrency:** 8 parallel `PostToolUseFailure` events in one session left 8 `pending_failures` and 8 ledger entries. No lost updates (both stores are `flock`ed).
- **Secrets:** see criterion 2. A signature like `password hunter2pass` (no `=` or `:`) is kept as is. That is the redaction patterns' scope (ISSUE-01), not this feature's.
- **Reproduced defects:** I2, I3, I4, M1, M2 (scenarios above).

## Documentation conflicts and unresolved decisions

- Q14's wording against the redact-then-cap order (Q3).
- The issue's "source from the newest pending failure" against story 20 and the session-start notice's own flow (I2, I4): `learn` has no way to say which failure it explains.
- The session-state contract for ISSUE-07 is not written down outside the issue (M3).
- Relatedness: does the program name count, and how are compound commands handled (I3, Q1)?

## Recommended remediation order

1. I1: split the URL literal in `tests/test_failures.py`; rerun `./check`.
2. I2 + I4: decide how `learn` names the failure (recommended: `--failed '<command>'`, mentioned in the notice); add a test that learns in the third session.
3. I3 (+ Q1): segment-aware relatedness with the new table rows. Do this before ISSUE-07 merges.
4. M3: document the session-state keys for ISSUE-07.
5. M1, M2, M4 when convenient.

## Final verdict

**Changes required.** I1 and I2 block approval. Everything else is Approved with non-blocking notes once those two are fixed, provided I3 is done before ISSUE-07 merges.
