# ISSUE-05: Learn from what went wrong

## Parent PRD
PRD-01 · **Parent Plan:** PLAN-01, Phase 2d

## What to build
- When a Bash command fails, the plugin keeps the command and a short, redacted error signature for the session, and counts it across sessions.
- When a later command in the same session succeeds and is related to the failed one, the pair waits for Claude to record a lesson. ISSUE-07's Stop gate asks for it; this issue only exposes the pending pairs in session state.
- `nsit learn` records the lesson with the failure as its source.
- A command that a lesson says fails is denied once per session, with the lesson.
- A command that failed in two sessions with no lesson is reported at session start.

Design record Q10.

### Required details
- **`PostToolUseFailure`** (Bash only; skip `nsit` commands and `is_interrupt: true`):
  - Signature: the first non-empty line after the `Exit code N` line (or the first line when there is none), trimmed, at most 160 characters, redacted.
  - Command: redacted, at most 200 characters.
  - Session state `pending_failures` gets `{command, signature, at}`, at most 10 entries.
  - The ledger `failures` entry is upserted by (normalised command, signature): `count += 1`, the session id added to `sessions` (at most 10), `last` updated. The list is capped at 50, dropping the oldest.
  - Answer: `additionalContext` only when a lesson already covers this command (`Known: lesson r6: <text>`). Otherwise nothing.
- **Relatedness** of a failed and a succeeding command (`PostToolUse` Bash), as a public function:
  - Both must be project commands. A first word in a trivial set (`ls cd cat echo pwd head tail grep rg find which mkdir touch cp mv rm sed awk wc sort less more file stat true false`, and `git status|log|diff|show`) means not related.
  - They are related if they share a significant token: tokens are split on spaces, with leading environment assignments and flags dropped, path tokens reduced to their basename, and runner words dropped (`npm pnpm yarn bun npx pnpx bunx node python python3 py uv uvx poetry pipenv sh bash zsh make run exec -m dlx`).
  - On a related success: move the failure to `pending_lessons: [{failed, signature, fixed}]` (redacted) and remove it from `pending_failures`.
- **`nsit learn '<what works>' --why '<what failed>'`** takes the same options as `remember` (dedupe, scope and enforcement come from their own features).
  - `kind: lesson`; `by` defaults to `Claude (learned from a failed command)`.
  - `source`: `{type: "failure", command, error}` from the newest pending lesson (or the newest pending failure) in the session, else `{type: "chat"}`.
  - Clears the session's `pending_lessons`.
  - Rendered under "Learned from failures".
- **Recurrence**: on `PreToolUse` Bash, a command whose normalised form equals the source command of an active lesson is denied once per session:
  > This command failed here before (<signature>). Lesson r6: <text> Why: <why>. Run it again unchanged if you are sure it applies now.
- **`SessionStart`**: ledger failures with `count >= 2` across at least 2 sessions and no lesson whose source command matches. At most 3, as:
  > `<command>` failed in N sessions (<signature>) and no lesson explains it. When you find how it works here, record it with nsit learn.

## Acceptance criteria
- [ ] Relatedness table tests (at least 12 cases), e.g.:

  | Failed | Succeeded | Related? |
  |---|---|---|
  | `npm test` | `pnpm test` | yes |
  | `pytest` | `python -m pytest tests` | yes |
  | `make build` | `make -C app build` | yes |
  | `ls x` | `ls y` | no |
  | `npm test` | `pnpm lint` | no |
  | `node a/server.js` | `node dist/server.js` | yes |

- [ ] A failure event with a secret in the command or error leaves no secret in state or the ledger.
- [ ] Fail, then related success, leaves a pending lesson in session state. `nsit learn` with that session id records a lesson whose source is the failure, renders it under "Learned from failures", and clears the pending lesson.
- [ ] A repeat of the lesson's failed command is denied once per session with the lesson, and allowed on the second try.
- [ ] Two sessions failing on the same command with no lesson produce the session-start notice; after `nsit learn` it stops.
- [ ] `scripts/test` passes on both Pythons.

## Blocked by
ISSUE-01
## User stories addressed
18, 20, 21 (19 lands with ISSUE-07)
