# Decision log

What was decided, what was weighed against it, and why. The full question-by-question record is `.work/grills/project-memory-plugin.md`. The facts behind it, quoted from the Claude Code docs or observed in a scratch spike, are in `.work/research/harness-facts.md`. Decisions changed by the independent reviews (`.work/reviews/`) and by the integration (ISSUE-09) are folded into the entry they belong to.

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
- **A turn counts as recorded only after the command succeeded**, seen in `PostToolUse` on the rewritten command, not when it was approved.
- **Rejected:**
  - An MCP server: a long-running process, and it still needs approval.
  - Claude editing the memory file itself: it needs approval, and the format drifts.

## D3. Memory lives in files Claude Code already loads
- **Chosen:** a ledger, `.claude/never-say-it-twice/memory.json`, rendered into `.claude/rules/never-say-it-twice.md` (always loaded) and `.claude/rules/never-say-it-twice/<scope>.md` with `paths:` frontmatter and a `# Project memory for <globs>` heading (loaded by Claude Code only in those folders). A rule comes back next session with no hook running, and reaches a teammate who never installed the plugin.
- **Never into the home folder** (REVIEW-10 M7). When the project root is the home folder, `~/.claude/rules/` would load in every project, so nothing is rendered there: the ledger still keeps the rules, and session start says once `never-say-it-twice: not writing rules into your home folder; start Claude Code in a project folder`.
- **Rejected:**
  - A private store injected by hooks: invisible to teammates, and every rule is paid for on every turn.
  - A managed block inside `CLAUDE.md`: mixes generated and hand-written lines, and grows the always-loaded file.

## D4. Every rule says why, who, when, where from, where it applies, and when it ends
- When no reason was given, the rule says "reason not given". A reason is never invented.
- **Rendered order:** `- <text>. Why: <why>.`, then the features' sentences in a fixed order (`Enforced: …`, `Ends: …`, `Applies to: …` / `Applies before commands matching …` / `Applies to tasks about: …`), then `(<by>, <YYYY-MM-DD>, <source>[: "<quote>"][, replaces …]) [<id>]`. The same line is used in the rule files, `nsit list`, and every deny and notice.

## D5. Rules end themselves on conditions the plugin can check
- **Conditions:** `merged:<branch>`, `tag:<glob>` (the release ships), `version:>=x.y.z`, `date:`, `exists:`, `gone:`, `commit:<text>`. They are checked at session start and before every prompt, and again for a rule the moment a hook is about to block or surface it, so a rule whose condition was met mid-turn never acts after its end. Claude is told in the same answer that a rule ended and why. An ended rule is neither surfaced, enforced nor rendered.
- **`merged:<branch>` ends only on a merge of that branch.** Through the merge-commit path, only real merge commits count, and only those whose default subject (git, GitHub, GitLab) names the exact branch as the source. A merge *into* the branch, a longer branch name, or work on the branch itself never ends the rule. The issue's first wording ("a subject containing `merge` and the branch name") ended rules whenever `main` was merged into the branch.
- **A `merged:` rule made on the branch it names** (REVIEW-10 I3) records the branch it was made on (`made_on`) and whether its commit was the branch's own work (no other local branch had it). Then, once on another branch (a detached `HEAD` is on none, REVIEW-11 N5), that commit (or the branch tip) being an ancestor of `HEAD` ends the rule, even after a fast-forward with nothing committed after the rule, and after the branch is deleted. A rule made elsewhere still needs a branch commit after the rule, so a branch just created at `HEAD` is never "merged". Accepted: a new branch cut from the named one also counts as a merge. Squash merges are not detected: they leave neither the branch commits nor a merge subject.
- **When a rule's baseline commit is gone** (history rewritten, a shallow clone), `merged:` and `commit:` are measured from the rule's creation time, and `nsit check` says so.
- **Fallback:** a condition no form fits stays as text and is retired by hand.
- **Rejected:** asking a model whether a rule is over.

## D6. Stale instructions are found by a deterministic scanner
- **Flagged:** paths that no longer exist; package scripts and `make` targets that are gone; npm commands in a pnpm, yarn or bun project; folder rules whose folders are gone; near-duplicate lines across instruction files.
- **When:** at session start, and after a change that can move code. Each finding is reported once per session.
- **The scanner reports only what is certainly stale, and never suggests breaking a correct line.** Every finding reaches Claude, and the person accepts every change, so a false finding costs more than a missed one. The issue's broad checks reported MIME types, branches, built-ins and "never run `npm install`".
  - A path counts only when its first folder exists.
  - Package-manager commands skip built-ins, flags, files, global installs, lines that say not to run them, and workspaces. Only npm and `pnpm run` names are checked against scripts, because pnpm, yarn and bun also run binaries by name.
  - `make` skips variables, calls with flags, and comments.
  - Folder rules for skipped folders (`vendor`, `dist`, …) are not checked.

## D7. Scope uses Claude Code's own loader where one exists
- **Folders:** `paths:` frontmatter.
- **Commands and kinds of task:** rules surfaced by hooks.
- **Before the first matching action:** a hook reminder arrives after the tool has already run, so the first matching command, or a write into a scoped folder whose rule has not loaded, is denied once with the rule. The reason starts `Project memory for this folder (shown once per session):` (or `… for this command …`) and ends `If the command already follows it, run it again unchanged.` A prompt rule arrives as context under `Project memory for this kind of task:`. Claude repeats the action knowing it.
- **A rule counts as surfaced** once shown, once its folder file is loaded by a `Read`, and once Claude recorded, learned, confirmed or updated it in that session (for every trigger). A real run denied Claude's first `Edit` under `src/api/` with the folder rule it had just recorded.

## D8. Enforcement is a ladder
- **"Never" rules** (`--block-command`, `--block-paths`) block from the start.
- **Detected rules** (`--detect-command`) remind once and block from the second break, across sessions. The escalation is recorded and shown.
- **Every block** names the rule, why, who and when, and how to update or retire it.
- **An end condition** lifts the block (D5).
- **A "never" rule kept without enforcement is not enforced by guesswork.** When its text forbids a command (`never`, `don't`, `do not`, `stop`, `no more`, then `run`/`use` or a back-ticked command), `remember` and `learn` print one line, `To enforce it, run: nsit update rN --block-command '<regex>'`, with a conservative pattern for a named program (`\bgit\s+push\b`) or a placeholder. It never blocks on its own.

## D9. Three layers make sure Claude records
- **The protocol at session start:** one text in one place (`features/protocol.py`), at most 1,800 characters, written as facts and usage: where rules load from, when to record, `nsit` as its own command with single quotes, `remember … --why`, the scope, `--until`, enforcement and cleaning options, `learn`, `retire`, `list`, `help`. A test fails if it names an option or subcommand `nsit help` does not list. Notices (ended rules, stale instructions, repeated failures, size) are separate short handlers.
- **A nudge** next to a prompt that reads like a decision or a repeated correction. `until`, `instead of` and `for now` count only outside a task sentence: one with no subject that says how the current task goes (`keep going`, `continue`, `later`, `this function`/`loop`, or `until` the tests/build/it pass, go green or compile). "Run the tests until they pass" gets nothing; "Keep the flag off until the migration is done", "Use pnpm instead of npm here" and "Use Vitest instead of Jest in this project" get the nudge. A place (`here`, `in this …`) or a file name does not make a task sentence: REVIEW-10's first cut counted them and silenced such decisions (REVIEW-11 N2). So "Use map instead of a for loop here" gets the nudge too, but never the Stop gate.
- **One Stop gate per turn** when a decision said outright or a fail-then-fix was left unrecorded. Only strong phrases arm it (`from now on`, `going forward`, `from here on`, `we decided`, `we agreed`, `let's agree`, `the rule is`, `remember that/to`, `don't ever`, `do not ever`, `stop using/doing/running`, `no more`, and `always`/`never` then a verb where an order starts: at a sentence or clause start, or after `we`/`you`), and so does a repeated correction that is also a decision. Every other decision signal only gets the nudge (REVIEW-10 I2: 6 of 14 ordinary task prompts used to arm it, one extra turn each). A complaint or report after `always`/`never` is not an order (`you always break the build`, `we never got the email`: `break`, `forget`, common past tenses and `-ed` words other than `need`, `feed`, …), and `no more than` is a number, not a rule (REVIEW-11 N7). Accepted: a decision reported in passing (`we decided on Redis last week`) still arms the gate; it usually is one. Each thing is asked about once: the decision signal is cleared and asked lessons are remembered, and a Stop that follows a Stop block (`stop_hook_active`) asks nothing.

## D10. Lessons come from failures, not guesses
- A failed command plus a related command that then worked becomes a pending lesson, and Claude records it.
- **Related** means the main simple commands (after `cd …&&`, without redirections, pipeline tails or environment assignments) share a significant token, runner words (`npm`, `node`, `run`, …) and flags left out. A package script `name:variant` shares `name` (`npm test` → `npm run test:ci`). When either command has no significant token left, the two must be the same command once leading environment assignments are dropped, flags kept (`node --test` → `TZ=UTC node --test`).
- **`learn --failed '<command>'`** ties a lesson to the failure it explains; without it, the failure whose command shares the most words with the lesson, or the only pending one. The repeated-failure notice names the `--failed` value; the Stop gate does when that value would match.
- **A lesson's default `by`** is `Claude (learned from a failed command)` only when its source is a failure; a chat lesson is by `Claude` (REVIEW-10 M3), so the line never names a failed command next to "said in chat".
- **A lesson comes before a related command too** (from the final e2e run, long-run L6, where a loaded lesson was not followed). An active lesson from a failure denies, once per lesson and session, the command it failed on and any command that is related to it (as above) but does not yet follow it. `learn` keeps the fix command in the lesson's source (`fixed`) when it knows one; a command follows the lesson when it carries every word the fix's main command added (`TZ=UTC`, `test:ci`; `run`, `exec` and `--` aside), or, when the fix added none, contains the whole fix. When no fix was kept, a command that carries a word the lesson's text names and the failed command lacks (`npm run test:ci` under "Run the tests with npm run test:ci") counts as following it, so the lesson's own fix always runs. A kept fix decides on its own: the lesson "Run the date tests with TZ=UTC pnpm test" still denies `pnpm test date` (REVIEW-12 P2). `learn --failed` keeps the fix as well: the session's pending lesson wins over the ledger's failure entry (REVIEW-11 N1). Not caught: a command ISSUE-05 does not call related, such as `node --test …` after `pnpm test` failed.
- A command that failed in two sessions with no lesson is reported.
- **A failure a pipe hid counts** (ISSUE-10). A Bash call that exits 0 is a failure when its status was masked (the last stage is `tail`, `head`, `grep`, `less`, `more`, `cat`, `tee`, `sed`, `awk`, `sort`, `uniq`, `wc` or `cut` after `|` or `|&`, or the line ends in `|| true` / `; true`), its first project command is not trivial and not `nsit`, and its stdout or stderr shows a conservative marker. A test count must be above 0; `Error:` counts only at the start of a line, so a passing test that logs an error does not. `|| :` and `|| exit 0` are not counted: the issue names only `true`. The kept signature is the first marker line, redacted and cut like any error. Such a call is never taken as the fix for an earlier failure.

## D11. Clean by construction
- **A duplicate has the same direction as well as the same words.** Every negation (`not`, `no`, `never`, `don't`, `instead of`, `rather than`, `over` after "prefer") is one token; what each attaches to, and the order alternatives come in, must match. A reversal is related, so it needs `--replaces`, never a silent "confirmed again".
- **A duplicate confirms the existing rule and keeps what the new call adds.** A new `--until`, scope or enforcement option is added to it (history `updated`); a value that differs is refused with exit 3 and points at `nsit update`. `--force-new` does not override a duplicate.
- **A related rule must say whether it replaces an earlier rule or keeps both:** `--replaces <id>` or `--force-new`. Related means two shared salient tokens covering half of the shorter text, or different members of one alternatives family about the same subject. A line that shares only a family word is never listed.
- **`--replaces-line <file>:<line>`** removes one hand-written line the refusal would list (a list item or plain sentence line related to the new rule), and the old text is kept in the rule's history.
- These checks run for `learn` exactly as for `remember`: both go through one record step.
- **The always-on file is kept short:** above 30 rules, session start asks for a merge.

## D12. Python 3.9 standard library behind a `sh` wrapper
- **Why:** organisers confirmed `python3` 3.9+ on the scoring machine, and Node.js was not confirmed.
- **Fallback:** without Python the session gets one warning and continues.
- **Isolation:** Python runs with `-E -s` and without the current folder on `sys.path`, which is what `-I` does, so nothing in the project can shadow a module. `-I` itself is not used, because Python 2 rejects it before the version check can print the off message.

## D13. No network, no model calls, no secrets
- Every string persisted passes one redaction function. **Redact, then cap:** capping first could cut a secret in half and keep the half.
- **A secret said in words is a secret** (REVIEW-10 I1). After the whole word `password`, `passwd`, `pwd`, `passphrase`, `secret`, `token`, `api key`, `access key`, `private key` or `client secret` (plurals too, never inside `tokenizer` or `secretary`) and an explicit `is`, `are`, `was`, `were`, `:`, `=`, `->` or `=>`, the next token is redacted unless it is one of a short list of prose words (`valid`, `invalid`, `expired`, `required`, `missing`, `set`, `stored`, `hashed`, `rotated`, `revoked`, `empty`, `out`, `that`, `null`, `not`, …). **Never keeping a secret wins over prose** (REVIEW-12 P1): REVIEW-11's first fix redacted only credential-looking values, which kept `swordfish`, `SummerTime` and `Letmein`; a rule that says "the password is rotated" stays readable, one that says "the token is 32 bytes" loses a word. Without this, "the database password is X" was kept as a rule's default quote.
- **More wordings** (REVIEW-11 N4): `->` and `=>` count as explicit, like `is`. The weaker wordings take only a value that looks like a credential (quoted, a digit or a symbol, 12+ characters of mixed case, or a 20+ character hyphenated passphrase): a qualifier (`the password for staging X`), a comma, a list (`tokens were X, Y and Z`), `log in with X as the password`, or a plain space after the secret word. After a plain space, an unquoted value of 6+ characters with a letter and a digit goes in any case (`use password hunter22`, `password ADMIN2024`), and only two name shapes stay: an API version (`token v1beta1`, `v2alpha3`) and the resource right after `kubectl [flags] get|describe|delete secret(s)` (`app1-tls`; nothing but flags between `kubectl` and the verb, and only after `secret`/`secrets`), so two different kubectl failures keep two keys. **Never keeping a secret wins here too** (REVIEW-12 P3, decided after a first cut that required mixed case or 12+ characters and kept `hunter22`). Accepted cost: an ordinary name with a digit after a bare secret word goes, e.g. `the password field1`. `Unexpected token '='` stays (no letter and digit). A regex cannot be complete.
- **Redaction is a superset of `./check`'s secret scan** (REVIEW-10 M6): no length bound on a URL scheme, user or password, or a private-key label, and `Bearer` needs no word boundary. URL credentials are found from each `://`, so the scan stays linear.
- **Patterns are validated, never redacted.** Globs and regexes for scope and enforcement, and `--when-prompt` words, are stored byte-for-byte. A pattern that redaction would change is refused with a message, because a silently rewritten pattern leaves a rule that looks scoped or enforced but is not.
- `.env` files are never read. Error text is cut to one line before it is redacted.
- The repository holds no secret-shaped literal: tests build sample tokens from parts at runtime.

## D14. Hooks: one answer, and one feature's failure never silences the others
- **Handler isolation:** each hook handler runs on its own; an error is logged with the feature's name in `errors.log` and its contribution is skipped. The first design said "on any exception, answer nothing"; review showed that would drop the protocol and every block on one bug.
- **A read-only project still gets the nudge** (REVIEW-10 M4): a failure to save the prompt's signal is logged (when it can be) and the nudge is still given; only the Stop gate, which needs the saved signal, is lost.
- **A very long command is cheap** (REVIEW-10 M1): only its first 20,000 characters are split into shell words (`shlex` is quadratic on one long word), and only a command that starts with `NSIT_SESSION_ID=` is checked as the plugin's own approved call. A 500,000-character Bash command is handled in well under a second per hook. The lesson gate splits a command into words once per hook and reads each lesson's text as a word set, never one regex per word, so 50 lessons against a long command stay fast (REVIEW-12 P4).
- **`PreToolUse` merging:** any deny wins over the approval, so a denied non-`nsit` command is never approved. A block (enforcement) stands alone: its reasons replace a surface-once or lesson reason for the same call, so a blocked folder answers with the block, never first with a reminder. Other denies are joined into one reason. The plugin's own `nsit` call is never gated or blocked.

## D15. Kick-off ideas that were weighed and dropped
- **A plugin-held `GUIDELINES.md`, injected with every prompt and rewritten after every reply.** The plugin folder is shared by every project and replaced on update. A whole-file injection ignores scope. A rewrite every turn costs a tool call each time, and drifts.
- **An auto-maintained `AGENTS.md` block with stack, libraries, glossary and directories.** It restates what Claude can read itself, and it goes stale. Project facts are detected and used for the stale-instruction checks instead.

## Open risks
- A Stop gate false positive costs one short extra turn.
- The surface-once deny costs one retried tool call per rule per session.
- A command pattern Claude writes can over-block. Every block says how to fix the rule.
- A scoped rule whose surface-once deny was dropped for a block on the same call counts as surfaced without being shown; the block names its own rule only.
