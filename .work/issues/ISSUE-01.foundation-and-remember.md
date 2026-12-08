# ISSUE-01: Foundation and "remember" (tracer bullet)

## Parent PRD
PRD-01: Project memory plugin (`../prds/PRD-01 - project-memory-plugin.md`)

## Parent Plan
PLAN-01: Project memory plugin (`../plans/PLAN-01.project-memory-plugin.md`), Phase 1

## What to build

The thinnest complete path through every layer:
1. A session starts and the plugin injects its recording protocol.
2. The person states a decision and Claude runs `nsit remember '…' --why '…'`.
3. The plugin's own `PreToolUse` hook approves that exact command and adds the session id and project root.
4. The CLI stores the rule in the ledger, rendered into the always-loaded rule file.
5. In the next session Claude Code loads that file by itself.

Build the skeleton every later issue extends: the `sh` wrapper, the hook dispatcher with feature registration, the ledger store, redaction, the renderer and session state. Contracts: PRD sections "Modules", "CLI contract", "Ledger schema", "Files written", "Hook map". Reasons: design record Q1–Q4, Q12–Q15.

### Required details
- **`solution/bin/nsit`** is POSIX `sh` (passes `shellcheck`):
  - Resolves its own directory.
  - Picks `$NSIT_PYTHON` if set (tests use it to force a version), else `python3`.
  - Requires Python ≥ 3.9 and runs it with `-I`.
  - If Python is missing or too old:
    - `nsit hook session-start` prints `{"systemMessage": "never-say-it-twice is off: it needs python3 3.9 or later."}` and exits 0.
    - Any other `hook` event prints nothing and exits 0.
    - A CLI call prints the same sentence to stderr and exits 1.
- **`solution/hooks/hooks.json`**: exec form, `"command": "sh"`, `"args": ["${CLAUDE_PLUGIN_ROOT}/bin/nsit", "hook", "<event>"]`, timeout 10 seconds. Events and matchers as in the PRD hook map (register all six now, even where the handler list is still empty).
- **Dispatcher**: `nsit hook <event>` reads the event JSON from stdin and resolves the project root (`CLAUDE_PROJECT_DIR`, else the event's `cwd`). It calls each registered feature's handler, merges the contributions, prints one JSON object or nothing, and exits 0.
  - On any exception it appends a line to `state/errors.log` and prints nothing.
  - Merging: `additionalContext` strings joined with blank lines. For `PreToolUse`, any deny wins over allow, and reasons are joined. `updatedInput` comes only from the `nsit` approval. Top-level `decision: block` for `Stop`. `systemMessage` strings joined.
- **Project root for the CLI**: `NSIT_PROJECT_DIR`, else `CLAUDE_PROJECT_DIR`. Else walk up from the current directory to the first folder containing `.claude/never-say-it-twice/` or `.git`. Else the current directory.
- **Command guard (approval)**: approve a Bash command only if, after leading whitespace, it starts with the word `nsit` followed by a known subcommand, and it contains none of the following outside single quotes:
  - `;` `&` `|` `<` `>`
  - a newline
  - `` ` `` or `$`

  Inside double quotes, `` ` `` and `$` are still forbidden. Approved commands get `updatedInput` with the original input, and the command prefixed `NSIT_SESSION_ID=<id> NSIT_PROJECT_DIR=<quoted root> `, plus `permissionDecision: "allow"`. Anything else gets no answer from this feature.
- **Ledger store**:
  - Ledger at `.claude/never-say-it-twice/memory.json`, schema v1 (PRD).
  - Atomic write (temp file plus `os.replace`) under an `fcntl` lock.
  - Stable ids `r1`, `r2`, … (never reused).
  - A history event appended on every change.
  - Creates `.claude/never-say-it-twice/state/.gitignore` containing `*`.
- **Redaction**: one function applied to every string before it is persisted (ledger, rendered files, state). It must neutralise at least:
  - Every pattern in `./check`'s secret regex.
  - JWTs.
  - `key=value` and `key: value` where the key names a secret (`password`, `passwd`, `pwd`, `secret`, `token`, `api_key`/`apikey`/`api-key`, `access_key`, `private_key`, `client_secret`, `auth`).
  - Long high-entropy strings (32+ characters of base64 or hex alphabet, mixing letters and digits).

  Replacement text: `[redacted]`. The CLI tells Claude when something was redacted.
- **`nsit remember '<rule>' --why '<reason>' [--by] [--quote]`**:
  - Rule text and why are required and non-empty after trimming (usage error, exit 2).
  - `--by` defaults to the project's `git config user.name`, else `the person`.
  - `created` is UTC.
  - `source` is `{type: "chat", session: $NSIT_SESSION_ID or null, quote: redacted --quote or the session's last prompt excerpt from state}`.
  - Text capped at 300 characters and why at 300 characters (truncated with `…`).
  - Prints the id, the rendered line and the file written. Exit 0.
  - Other options in the PRD contract may be accepted and stored as-is, but their behaviour belongs to later issues. Do not implement them here.
- **`nsit list [--all]`, `nsit show <id>`, `nsit help`**: `help` lists every subcommand and option with one line each.
- **Renderer**: rebuilds `.claude/rules/never-say-it-twice.md` from active rules with no folder scope.
  - A generated-file header comment naming the ledger and saying to change rules with `nsit`.
  - A one-line description.
  - Sections "Rules" and "Learned from failures".
  - One line per rule: `- <text> Why: <why>. (<by>, <YYYY-MM-DD>, <source in words>) [<id>]`.
  - No file when there are no rules (remove it if it exists).
  - Writes only when content changed.
- **Session state**: `state/sessions/<session_id>.json`.
  - `UserPromptSubmit` records the turn number and a redacted prompt excerpt (first 280 characters).
  - The `nsit` approval records "recorded this turn".
  - `SessionStart` removes session files older than seven days.
- **`SessionStart` answer**: the protocol as `additionalContext`, at most 1,500 characters, written as facts rather than commands. It names:
  - Where kept rules load from.
  - When to record (a decision, preference, convention, name or correction, even in passing).
  - The `remember` syntax with single quotes.
  - "reason not given" when none was given.
  - `nsit learn`, `nsit retire`, `nsit help`.

  It also renders.
- **Tests** under `tests/` with `unittest`, plus `scripts/test`, which runs the suite on `/usr/bin/python3` (3.9) when present and on `python3`, failing if either fails. Also run `shellcheck` on `solution/bin/nsit` and `claude plugin validate solution` when `claude` is installed.
- **Manifest**:
  - `plugin.json`: name `never-say-it-twice`, version `0.1.0`, a real description, author `Ognjen Jevremovic`, license `MIT`, keywords.
  - `.claude-plugin/marketplace.json`: owner `Ognjen Jevremovic`.
  - Add `LICENSE` (MIT) at the repo root.

## Acceptance criteria
- [ ] `claude plugin validate solution` passes; `shellcheck solution/bin/nsit` is clean.
- [ ] With `NSIT_PYTHON` pointing at a missing binary: `nsit hook session-start` prints the one-line `systemMessage` JSON and exits 0; `nsit hook pre-tool-use` prints nothing and exits 0; `nsit list` exits 1 with the sentence on stderr.
- [ ] `nsit hook pre-tool-use` with a Bash event for `nsit remember 'Use pnpm' --why 'lockfile'` answers `allow` with `updatedInput.command` prefixed by `NSIT_SESSION_ID=` and `NSIT_PROJECT_DIR=`, keeping the other input fields. It answers nothing for each of:
  - `nsit remember 'x' --why 'y'; rm -rf /`
  - `nsit remember "$(cat .env)" --why y`
  - `` nsit remember `id` --why y ``
  - `nsit list | sh`
  - `nsit remember x --why y > /etc/x`
  - `nsitx list`
  - `echo nsit list`
- [ ] `nsit remember` stores a rule with every schema field (who, when, why, source with session and quote), renders the exact line format, and prints id, line and file. A missing `--why` or empty text exits 2 and stores nothing.
- [ ] Redaction: each of these, placed in text, why and quote, leaves no match of `./check`'s secret regex (or the original value) in any written file, and the CLI reports the redaction:
  - an `sk-ant-` key
  - a `ghp_` token
  - an `AKIA` id
  - a private key header
  - a database URL with a user name and password before the host
  - `Bearer <40 chars>`
  - `password=hunter2`
  - a JWT
- [ ] `nsit hook session-start` returns the protocol (≤ 1,500 characters) and re-renders. The rule file is absent with no rules and present after one.
- [ ] Ledger writes are atomic and ids are never reused after a rule ends (simulate with a manual status change).
- [ ] A handler that raises does not change the hook's exit code (0), and the error lands in `state/errors.log`.
- [ ] `scripts/test` passes on Python 3.9 and the newest Python.

## Blocked by
None. Can start immediately.

## User stories addressed
1–6, 31, 32, 34–37 (PRD-01)
