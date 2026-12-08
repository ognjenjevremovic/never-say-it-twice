# Decision log

What was decided, what was weighed against it, and why. The full question-by-question record is `.work/grills/project-memory-plugin.md`. The facts behind it, quoted from the Claude Code docs or observed in a scratch spike, are in `.work/research/harness-facts.md`.

## D1. Claude decides what is worth keeping; code keeps it
- **Chosen:** the Claude already in the session records decisions, corrections and lessons through one command, `nsit`. Plugin code validates, deduplicates, redacts, stores and renders.
- **Rejected:**
  - A second model call that extracts decisions from the transcript: it costs money and time on every session, and it sees less than the agent that was there.
  - Regular expressions that store the person's sentences: brittle, and they store junk.
- **Kept from the rejected idea:** a regex signal that only nudges Claude and arms a Stop gate (D9).

## D2. Recording never waits for a permission prompt
- **Chosen:** the plugin's `PreToolUse` hook approves its own `nsit` command and adds the session id and project root to it. The approval is narrow: no pipes, chaining, redirection, `$` or back-ticks outside single quotes. Anything else goes through the normal permission flow.
- **The approved command runs the plugin's own binary by absolute path**, not whatever `nsit` comes first on `PATH`, so the approval can never run another program of that name.
- **A call that asks to disable the sandbox (`dangerouslyDisableSandbox`) is not approved**; it goes through the normal permission flow.
- **Rejected:**
  - An MCP server: a long-running process, and it still needs approval.
  - Claude editing the memory file itself: it needs approval, and the format drifts.

## D3. Memory lives in files Claude Code already loads
- **Chosen:** a ledger, `.claude/never-say-it-twice/memory.json`, rendered into `.claude/rules/never-say-it-twice.md` (always loaded) and `.claude/rules/never-say-it-twice/<scope>.md` with `paths:` frontmatter (loaded by Claude Code only in those folders). A rule comes back next session with no hook running, and reaches a teammate who never installed the plugin.
- **Rejected:**
  - A private store injected by hooks: invisible to teammates, and every rule is paid for on every turn.
  - A managed block inside `CLAUDE.md`: mixes generated and hand-written lines, and grows the always-loaded file.

## D4. Every rule says why, who, when, where from, where it applies, and when it ends
- When no reason was given, the rule says "reason not given". A reason is never invented.

## D5. Rules end themselves on conditions the plugin can check
- **Conditions:** `merged:<branch>`, `tag:<glob>` (the release ships), `version:>=x.y.z`, `date:`, `exists:`, `gone:`, `commit:<text>`. They are checked at session start and before every prompt. Claude is told in the same session that a rule ended and why.
- **Fallback:** a condition no form fits stays as text and is retired by hand.
- **Rejected:** asking a model whether a rule is over.

## D6. Stale instructions are found by a deterministic scanner
- **Flagged:**
  - paths that no longer exist;
  - package scripts and `make` targets that are gone;
  - npm commands in a pnpm, yarn or bun project;
  - folder rules whose folders are gone;
  - near-duplicate lines across instruction files.
- **When:** at session start, and after a change that can move code. Each finding is reported once per session.

## D7. Scope uses Claude Code's own loader where one exists
- **Folders:** `paths:` frontmatter.
- **Commands and kinds of task:** rules surfaced by hooks.
- **Before the first matching action:** a hook reminder arrives after the tool has already run, so the first matching command, or a write into a scoped folder whose rule has not loaded, is denied once with the rule. Claude repeats the action knowing it.

## D8. Enforcement is a ladder
- **"Never" rules** block from the start.
- **Detected rules** remind once and block from the second break, across sessions. The escalation is recorded and shown.
- **Every block** names the rule, why, who and when, and how to update or retire it.
- **An end condition** lifts the block.

## D9. Three layers make sure Claude records
- The protocol at session start.
- A nudge next to a prompt that reads like a decision or a repeated correction.
- One Stop gate per turn when a decision or a fail-then-fix was left unrecorded.

## D10. Lessons come from failures, not guesses
- A failed command plus a related command that then worked becomes a pending lesson, and Claude records it.
- A command a lesson says fails is stopped once per session with the lesson.
- A command that failed in two sessions with no lesson is reported.

## D11. Clean by construction
- A near-duplicate confirms the existing rule instead of adding a second one.
- A related rule must say whether it replaces an earlier rule or keeps both: `--replaces <id>` or `--force-new`.
- A new rule that outdates a hand-written line removes that one line (`--replaces-line file:line`), and the old text is kept in the rule's history.
- The always-on file is kept short.

## D12. Python 3.9 standard library behind a `sh` wrapper
- **Why:** organisers confirmed `python3` 3.9+ on the scoring machine, and Node.js was not confirmed.
- **Fallback:** without Python the session gets one warning and continues.
- **Isolation:** Python runs with `-I`, so nothing in the project can shadow a module.

## D13. No network, no model calls, no secrets
- Every string persisted passes one redaction function.
- `.env` files are never read.
- Error text is cut to one line before it is redacted.

## D14. Kick-off ideas that were weighed and dropped
- **A plugin-held `GUIDELINES.md`, injected with every prompt and rewritten after every reply.** The plugin folder is shared by every project and replaced on update. A whole-file injection ignores scope. A rewrite every turn costs a tool call each time, and drifts.
- **An auto-maintained `AGENTS.md` block with stack, libraries, glossary and directories.** It restates what Claude can read itself, and it goes stale. Project facts are detected and used for the stale-instruction checks instead.

## D15. Decided during delivery, after independent reviews
- **One failing feature never silences the others.** Each hook handler runs on its own; an error is logged with the feature's name and its contribution is skipped. The first design said "on any exception, answer nothing"; review showed that would drop the protocol and every block on one bug.
- **Patterns are validated, never redacted.** Globs and regexes for scope and enforcement are stored byte-for-byte. A pattern that redaction would change is refused with a message, because a silently rewritten pattern leaves a rule that looks scoped or enforced but is not.
- **Redact, then cap.** Capping first could cut a secret in half and keep the half.
- **A turn counts as recorded only after the command succeeded**, seen in `PostToolUse` on the rewritten command, not when it was approved.
- **Python runs with `-E -s` and without the current folder on `sys.path`**, which is what `-I` does, because Python 2 rejects `-I` before the version check can run and print the off message.
- **`merged:<branch>` ends only on a merge of that branch.** Through the merge-commit path, only real merge commits count, and only those whose default subject (git, GitHub, GitLab) names the exact branch as the source. A merge *into* the branch, a longer branch name, or work on the branch itself never ends the rule. The issue's first wording ("a subject containing `merge` and the branch name") ended rules whenever `main` was merged into the branch.
- **When a rule's baseline commit is gone** (history rewritten, a shallow clone), `merged:` and `commit:` are measured from the rule's creation time, and `nsit check` says so.
- **The staleness scanner reports only what is certainly stale, and never suggests breaking a correct line.** Every finding reaches Claude, and the person accepts every change, so a false finding costs more than a missed one. The issue's broad checks reported MIME types, branches, built-ins and "never run `npm install`".
  - A path counts only when its first folder exists.
  - Package-manager commands skip built-ins, flags, files, global installs, lines that say not to run them, and workspaces. Only npm and `pnpm run` names are checked against scripts, because pnpm, yarn and bun also run binaries by name.
  - `make` skips variables, calls with flags, and comments.
  - Folder rules for skipped folders (`vendor`, `dist`, …) are not checked.
- **A duplicate has the same direction as well as the same words.** Every negation (`not`, `no`, `never`, `don't`, `instead of`, `rather than`, `over` after "prefer") is one token; what each attaches to, and the order alternatives come in, must match. A reversal ("Do not mock the database" after "Mock the database", "Use npm, not pnpm" after "Use pnpm, not npm") is related, so it needs `--replaces`, never a silent "confirmed again".
- **No refusal from incidental overlap.** Related means two shared salient tokens (no stop words, negations, generic verbs `use run add keep make leave prefer`, or alternatives-family members) covering half of the shorter text, or different members of one family about the same subject: a shared salient word, the family's own subject (installing packages, running tests, indentation, quotes, the API), or one side about the whole project. A line that shares only a family word is never listed. The issue's plain overlap refused every "Use X, not Y" after the first and offered to delete unrelated lines.
- **`--replaces-line` removes only a line the refusal would list:** a list item or plain sentence line that is related to the new rule, numbered by `\r\n`, `\r` and `\n` only, everywhere.
- **A duplicate keeps what the new call adds.** A new `--until`, scope or enforcement option is added to the confirmed rule (history `updated`); a value that differs from the rule's is refused with exit 3 and points at `nsit update`. `--force-new` does not override a duplicate.

## Open risks
- A Stop gate false positive costs one short extra turn.
- The surface-once deny costs one retried tool call per rule per session.
- A command pattern Claude writes can over-block. Every block says how to fix the rule.
