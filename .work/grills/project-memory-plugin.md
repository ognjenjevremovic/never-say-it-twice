# Design grill: project memory plugin

Every question the design had to answer, the options compared ("Design It Twice"), and the answer locked in. Facts cited as S1–S8 are in `../research/harness-facts.md`. The public summary is `docs/decisions.md`.

Status: all questions answered; no open blockers. Open risks are listed at the end.

## Q1. Who decides what is worth remembering?

- **A. Claude, the agent in the session.** It already read the person's message and knows the code. The plugin tells it how to record, then validates, deduplicates, redacts and stores in code.
- **B. A second model call** from a hook (`claude -p` or a prompt hook) that reads the transcript and extracts decisions.
- **C. Regular expressions** over the person's message that store matching sentences.

**Locked: A, with C as a trigger only.** B pays a model call on the scorer's account, adds latency and needs a network note in the README, while the agent in the session already has the full context. C alone stores junk and misses phrasing it has never seen. C still earns a place: a cheap signal that raises a nudge next to the prompt and arms a Stop gate (Q9).

## Q2. How does Claude record without a permission prompt?

- **A. A CLI in the plugin's `bin/`**, which Claude runs as a bare command. The plugin's own `PreToolUse` hook approves exactly that command and prefixes the session id and project root (S2, S3).
- **B. An MCP server** with a `remember` tool: a long-running process, another runtime surface, still needs approval.
- **C. Claude writes the memory file with Write or Edit**: needs approval, and the format is only as good as the model's last edit.

**Locked: A.** The approval is narrow: the command must start with `nsit`, and contain no command substitution, pipe, chaining or redirection outside single quotes. Anything else goes through the normal permission flow, so the plugin can never approve a command it did not write.

## Q3. Where does memory live?

- **A. A plugin-private store** (plugin data or a hidden file) that hooks inject every session.
- **B. Claude Code's own instruction files**, rendered from a structured ledger: `.claude/rules/never-say-it-twice.md` for rules that apply everywhere, `.claude/rules/never-say-it-twice/<scope>.md` with `paths:` frontmatter for rules that apply to some folders. The ledger `.claude/never-say-it-twice/memory.json` holds the full record.
- **C. A managed block inside `CLAUDE.md`.**

**Locked: B.** Claude Code loads these files itself (S8), so a rule reaches the next session, and a teammate who has never installed the plugin, with no hook running. Folder scoping is Claude Code's own loader. C mixes generated lines into a file people edit by hand and grows the always-loaded file the guides ask to keep under 200 lines. The ledger is data, not instructions: it is never loaded into context, so the rendered rules do not duplicate it there.

## Q4. What does each kept rule say?

**Locked:** the rule; why (the reason given, or "reason not given": never invented); who said or agreed it (git `user.name`, or what Claude was told); when (UTC); where it came from (chat with a redacted quote, a failed command, or a moved instruction-file line); where it applies (everywhere, folders, a command, a kind of task); when it ends; whether it is enforced. Rendered lines carry why, who, when, scope and end condition in words, because a model reads them for the "careful read" score.

## Q5. How does a rule end?

- **A. Machine-checkable end conditions** evaluated by the plugin: `merged:<branch>`, `tag:<glob>` (a new matching tag: "once the release ships"), `version:>=X.Y.Z`, `date:YYYY-MM-DD`, `exists:<path>`, `gone:<path>`, `commit:<text>` (a commit after the rule whose message contains the text).
- **B. Claude judges, from a free-text condition, when the rule is over.**

**Locked: A, with B as the fallback.** Conditions are checked at session start and before every prompt (a git call or a file check, milliseconds). An ended rule leaves the rendered files, keeps its history in the ledger, and Claude is told in the same session that it ended and why, so it stops following it. A condition that fits no form is kept as text ("ends when the person says so") and ended with `nsit retire`.

## Q6. How does the plugin notice an instruction went stale because the code moved?

**Locked:** a deterministic scanner over `CLAUDE.md`, `CLAUDE.local.md`, `.claude/CLAUDE.md`, `AGENTS.md`, nested `CLAUDE.md` files and `.claude/rules/**`. It flags a back-ticked path that no longer exists; a `npm`/`pnpm`/`yarn`/`bun` script missing from `package.json`; npm commands when the only lockfile belongs to another package manager; a `make` target missing from the `Makefile`; and a plugin rule whose folders match no file any more. Findings go to Claude at session start and again after a change that can move code (a rename, a delete, an edit to `package.json` or a `Makefile`), each one once. Claude fixes human-written files with its own edit, which the person accepts.

Rejected: a model reading every instruction file to judge staleness (slow, costly, non-deterministic).

## Q7. How does a rule apply only where it belongs?

- **Folder:** `paths:` frontmatter, loaded by Claude Code on read or edit (S8).
- **Moment (a command):** `--when-command <regex>`, and **task (a kind of request):** `--when-prompt <words>`. Both live in the ledger only, because no loader exists for them.
- **Before the first matching action in a session**, the plugin surfaces the rule. A reminder after the tool ran would arrive too late (docs), so the first matching `Bash` call, or a `Write` into a scoped folder whose rule has not loaded yet, is denied once with the rule as the reason. Claude repeats the action knowing the rule. `--when-prompt` rules arrive next to the prompt.

Rejected: injecting every rule at every prompt; the guides call this the duplication and attention trap.

## Q8. How is a rule that keeps being broken stopped?

**Locked: an enforcement ladder.** A rule can name the action that breaks it: `--block-command <regex>` or `--block-paths <glob>` (blocked from the start, for "never" rules), or `--detect-command <regex>` (reminded first). The first break of a detected rule gets the reminder and is counted. The second break is denied, the rule is marked enforced in the ledger and the rendered file, and every later attempt is denied with the rule, its reason and its author. An end condition ends the block too: "leave checkout alone until the redesign is merged" stops blocking the moment it is merged.

## Q9. How do we make sure Claude actually records?

**Locked: three layers.**
1. The protocol, injected at session start (S1).
2. A `UserPromptSubmit` signal: decision or correction language ("from now on", "always", "never", "we decided", "instead of", "until", "I told you", "again") adds a one-line nudge next to the prompt.
3. A `Stop` gate: if a strong signal fired, or a failed command was followed by a working one, and nothing was recorded that turn, Claude is asked once to record or to say there is nothing to keep (S6).

Rejected: blocking the prompt; recording raw sentences without Claude (Q1 C).

## Q10. How does it learn from a failure?

**Locked.**
- `PostToolUseFailure` keeps the failed command and a short, redacted error signature for the session.
- When a later command in the same session succeeds and shares the project-specific word with the failed one (`npm test` failed, `pnpm test` worked), the pair is held for the Stop gate.
- Claude records the lesson with `nsit learn`.
- Failures also count across sessions in the ledger: the same command failing in two sessions with no lesson is reported at session start, and a command a lesson says fails is denied with the lesson.

## Q11. How are the instructions kept clean?

**Locked.**
- `nsit remember` compares the new rule with every active rule.
- A near-duplicate updates the existing rule ("confirmed again") instead of adding one.
- A related rule is refused until Claude says `--replaces <id>` (the old one ends, linked both ways) or `--force-new`.
- The same check runs over human-written instruction files. A related line is refused until Claude names `--replaces-line <file>:<line>`: the plugin removes that line, keeps its old text in the ledger history, and the rule lives on with its provenance in the plugin file. One copy, no contradiction.
- The scanner also reports near-duplicate lines across instruction files.
- The always-on file is capped, and Claude is asked to merge rules when it grows past the cap.

Rejected: rewriting the human line in place with provenance appended. The rule would then live in a file the plugin does not own, and ending or enforcing it later would mean editing that file again.

## Q12. Runtime?

- **A. Python 3.9+ standard library**, behind a POSIX `sh` wrapper that finds `python3`, checks the version, and degrades to a one-line warning at session start, never an error.
- **B. Node.js**, not confirmed by the organisers.
- **C. Pure `sh`**: no JSON parser without `jq`, which is not guaranteed.

**Locked: A.** Plain, readable code; no dependencies; `unittest` for tests. Python runs with `-I`, so nothing in the project directory can shadow a module.

## Q13. Model calls and network?

**Locked: none.** All judgment comes from the Claude already in the session; all checks are local file and git reads. Submission answer: "No".

## Q14. Secrets?

**Locked:** every string the plugin persists (ledger, rendered rules, session state) passes through one redaction function: provider key shapes, private key blocks, JWTs, credentials in URLs, bearer tokens, `key=value` pairs whose key names a secret, and long high-entropy strings. The plugin never reads `.env` files. Error text is cut to one short line before redaction. The patterns `./check` uses are a test oracle: no output of the plugin may match them.

## Q15. What goes where on disk?

**Locked.**
- `.claude/never-say-it-twice/memory.json` is the ledger. Commit it.
- `.claude/rules/never-say-it-twice.md` and `.claude/rules/never-say-it-twice/*.md` are rendered rules. Commit them.
- `.claude/never-say-it-twice/state/` is per-session scratch with its own `.gitignore`; files older than seven days are removed.
- Nothing is written outside the project.

## Q16. The ideas offered at kick-off

- **A plugin-held `GUIDELINES.md`, injected with every prompt and rewritten by Claude after every reply.** Rejected.
  - The plugin folder is shared by every project and replaced on update.
  - Injecting the whole file every turn spends attention and ignores scope.
  - A rewrite after every reply costs a tool call and an approval per turn, and drifts.
  - What survives: the plugin detects project facts (package manager, scripts, lockfiles), but uses them for checks, not as text injected into context.
- **An auto-maintained `AGENTS.md` block** with stack, libraries, glossary and directories, the way code-graph tools maintain theirs. Rejected.
  - It restates what Claude can read itself, and the guides exclude exactly that.
  - It goes stale.
  - It is none of the six jobs.
  - Project names and terms are still kept, as ordinary rules ("we call customers members").

## Q17. How do we prove it works?

**Locked.**
- `unittest` behaviour tests drive the public surfaces, the `nsit` CLI and `nsit hook <event>` with JSON on stdin, against temporary git projects, on Python 3.9 and the newest Python available.
- End-to-end scenario scripts run real Claude Code (`claude -p --plugin-dir`, the `./try-plugin` flags) over several sessions per job on a demo project created for this purpose.
- `./check` passes.

## Open risks (accepted)

- **The Stop gate can fire on a false positive** and cost one short extra turn. It is limited to strong signals and to one block per turn.
- **The surface-once deny costs one retried tool call per rule per session.** Chosen over a reminder that arrives after the action.
- **Command patterns are regular expressions written by Claude.** A bad pattern can over-block. Mitigations: patterns are anchored to command words, and every deny names the rule id and how to retire or update it.
- **Session identity comes from the hook.** A recording made outside a hooked Bash call (a person running `nsit` in a terminal) has no session id and says so.
