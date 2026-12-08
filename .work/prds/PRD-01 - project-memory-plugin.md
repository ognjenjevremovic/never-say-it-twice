# PRD-01: Project memory plugin ("never-say-it-twice")

Design record: `../grills/project-memory-plugin.md` (Q1–Q17). Harness facts: `../research/harness-facts.md`.

## Problem Statement

A developer works with Claude Code on a project day after day. Every session starts from zero:
- Something agreed in passing ("use pnpm, npm breaks the lockfile") is gone the next morning.
- A temporary instruction ("leave checkout alone until the redesign is merged") either vanishes or turns into a permanent order.
- `CLAUDE.md` lines go stale when the code moves.
- A rule for one folder sits in a file Claude reads everywhere, or nowhere.
- A command that failed yesterday fails again today for the same reason.
- A rule Claude has broken twice gets a third polite reminder instead of a locked door.

Pasting every remark into `CLAUDE.md` makes it long, contradictory and stale.

## Solution

A Claude Code plugin that gives Claude a project memory:
- Claude records decisions, corrections and lessons the moment they happen, through one small command. The plugin approves that command itself, so recording never waits on a permission prompt.
- The plugin keeps a ledger of each rule: who, when, why, where it came from, where it applies, and when it ends.
- It renders the rules into the instruction files Claude Code already loads, so they come back in the next session and reach a teammate without the plugin.
- Each folder rule loads only in its folder.
- Command and task rules surface at the moment they matter.
- Rules end themselves when their condition is met.
- Stale instructions are reported.
- A related rule replaces the old one instead of contradicting it.
- A rule that keeps being broken becomes a block.
- Nothing secret is ever kept.

## User Stories

### Remember what was agreed, and why
1. As a developer, I want a decision I state in passing to be kept, so that I never have to repeat it next session.
2. As a developer, I want each kept rule to say who said it, when, and why, so that I can trust it and know whom to ask.
3. As a developer, I want a rule without a stated reason to say "reason not given" instead of an invented one, so that the record stays honest.
4. As a developer, I want Claude to record without asking my permission for each recording, so that memory works in unattended runs too.
5. As a developer, I want to be told what was kept and where, so that nothing changes behind my back.
6. As a teammate without the plugin, I want the rules to arrive through committed files Claude Code already loads, so that I benefit without installing anything.
7. As a developer, I want Claude to be nudged when my message looks like a decision or correction, and asked once before it stops if it recorded nothing, so that in-passing remarks are not lost.

### Know when a rule stops applying
8. As a developer, I want to give a rule an end condition (a branch merged, a release tagged, a version reached, a date passed, a file created or removed, a commit mentioning something), so that it ends by itself.
9. As a developer, I want Claude to be told in the same session that a rule ended and why, so that it stops following it right away.
10. As a developer, I want ended rules kept in the history with their reason, so that I can see why something is no longer enforced.
11. As a developer, I want to be told when an instruction mentions a path, script, `make` target or package manager the project no longer has, so that stale instructions get fixed.
12. As a developer, I want a folder rule whose folder no longer exists to be reported, so that it can be moved or retired.
13. As a developer, I want to retire or update a rule with one command, so that I control the memory.

### Apply a rule only where it belongs
14. As a developer, I want a rule about one folder to load only when Claude works in that folder, so that it does not distract elsewhere.
15. As a developer, I want a rule about a command (tests, migrations, deploys) to come up before that command runs, so that it matters at the right moment.
16. As a developer, I want a rule about a kind of task ("when releasing") to come up when I ask for that task, so that it is there when relevant.
17. As a developer, I want a folder rule to come up before Claude writes a new file there, even if no file there was read, so that new files follow it too.

### Learn from what went wrong
18. As a developer, I want a failed command and the command that worked afterwards to become a lesson, so that the next session does it right the first time.
19. As a developer, I want Claude asked once, before it stops, to record a lesson after a fail-then-fix, so that lessons are not lost.
20. As a developer, I want a command that a lesson says fails to be stopped with the lesson, so that the same failure does not repeat.
21. As a developer, I want a command that failed in two sessions with no lesson to be reported at session start, so that someone writes down how it really works.

### Keep the instructions clean
22. As a developer, I want saying the same thing twice to update the existing rule, not add a duplicate.
23. As a developer, I want a rule that changes an earlier one to replace it, linked both ways, so that there is never a contradiction.
24. As a developer, I want a hand-written instruction line that a new rule outdates to be removed in favour of the new rule, with its old text kept in history, so that files stay short and consistent.
25. As a developer, I want near-duplicate lines across instruction files to be reported, so that I can merge them.
26. As a developer, I want the always-loaded rule file kept short, with Claude asked to merge rules when it grows, so that context stays focused.

### Stop a rule being broken again
27. As a developer, I want a "never" rule to block the action it forbids, with the rule, its reason and its author in the message.
28. As a developer, I want a rule that is broken twice to become a block automatically, recorded in the ledger, so that I stop repeating myself.
29. As a developer, I want a block with an end condition to lift by itself when the condition is met.
30. As a developer, I want every block to say how to update or retire the rule, so that a wrong pattern is easy to fix.

### Safety and operation
31. As a developer, I want no secret (key, token, password, `.env` value) ever written by the plugin, so that memory cannot leak credentials.
32. As a developer, I want the plugin to make no network or model calls, so that it adds no cost or data flow.
33. As a developer, I want hooks fast enough that I cannot feel them.
34. As a developer, I want a missing or old Python to produce one warning and no errors, so that my session never breaks.
35. As a developer, I want the plugin to approve only its own exact commands, never a command that chains or substitutes anything, so that auto-approval cannot be abused.
36. As a developer, I want to install the plugin with one command from the repo, and to read in the README what it does and what it writes where.
37. As a developer, I want `nsit list`, `nsit show <id>` and `nsit check`, so that I can inspect memory and stale instructions myself.

## Implementation Decisions

### Modules
Python 3.9+ standard library only, in a package under the plugin. Each module is deep, with a small interface:
- **Ledger store**: loads and saves the memory ledger atomically under a file lock. It assigns stable ids (`r1`, `r2`, …), appends history events, and is the only writer of the ledger.
- **Redaction**: one function every persisted string passes through.
- **Renderer**: rebuilds the rule files from the ledger, deterministically. It writes only when content changed and removes files whose rules are gone.
- **Conditions**: parses and evaluates end conditions against git and the file system.
- **Staleness scanner**: reads instruction files and project facts (package manager, scripts, `make` targets) and returns findings with file, line, problem and suggestion.
- **Similarity**: normalises text and scores duplicates and related rules or lines.
- **Command guard**: decides whether a Bash command is a safe, plugin-owned `nsit` call. It also normalises commands and decides whether a failed and a later successful command are related.
- **Signals**: detects decision, correction and repeated-correction language in a prompt (weak and strong).
- **Session state**: per-session scratch: turn, prompt excerpt, signals, recordings this turn, pending failures, rules surfaced, findings already reported.
- **CLI** (`nsit`): `remember`, `learn`, `retire`, `update`, `list`, `show`, `check`, `help`, and `hook <event>`.
- **Hook dispatcher**: reads the event JSON from stdin and calls each feature's handler for that event. It merges their contributions into one valid JSON answer, and never exits non-zero on its own failure.

Features (remember, scope, expiry, staleness, enforcement, failure learning, capture gates) register handlers with the dispatcher. They are separate modules, so they can be built in parallel.

### CLI contract (durable)
- `nsit remember '<rule>' --why '<reason>'`, with options:
  - `[--by '<who>']`
  - `[--quote '<their words>']`
  - `[--paths '<glob>[,<glob>…]']`
  - `[--when-command '<regex>']`
  - `[--when-prompt '<word>[,<word>…]']`
  - `[--until '<condition>']`
  - `[--block-command '<regex>']`
  - `[--block-paths '<glob>[,…]']`
  - `[--detect-command '<regex>']`
  - `[--replaces <id>]`
  - `[--replaces-line '<file>:<line>']`
  - `[--force-new]`
- `nsit learn '<what works>' --why '<what failed>'` takes the same options; its kind is `lesson` and its source is the last failure in the session when there is one.
- `nsit retire <id> --why '<reason>'`
- `nsit update <id> [same options]`
- `nsit list [--all]`, `nsit show <id>`, `nsit check`, `nsit help`.
- Exit codes:
  - 0: done.
  - 2: usage error.
  - 3: refused, with what to do next printed (a related rule or line needs `--replaces`, `--replaces-line` or `--force-new`).
- Output: a short plain-text confirmation naming the rule id, the rendered line, and the file it went to.

### Ledger schema (durable)
`{ "version": 1, "rules": [Rule], "failures": [Failure] }`

**Rule** fields:
- `id`, `kind` (`decision` | `lesson`), `text`, `why`, `by`
- `created` (UTC ISO-8601)
- `source`: `{type: chat|failure|file, session?, quote?, command?, error?, file?, line?}`
- `scope`: `{paths: [], commands: [], prompts: []}`
- `until`: `{kind, value, text}` or null
- `enforce`: `{block_commands: [], block_paths: [], detect_commands: [], mode: remind|block, breaks: 0}`
- `status` (`active` | `ended` | `replaced`), `ended` (`{at, reason}`), `replaces`, `replaced_by`
- `history`: `[{at, event, detail}]`

**Failure** fields: `{command, signature, count, sessions, last}`, capped at 50.

### Files written (durable)
All under the project.

| Path | What it holds | Notes |
|---|---|---|
| `.claude/never-say-it-twice/memory.json` | The ledger | Commit it |
| `.claude/rules/never-say-it-twice.md` | Rules that apply everywhere | Loaded at start |
| `.claude/rules/never-say-it-twice/<scope-slug>.md` | Folder rules, with `paths:` frontmatter | Loaded by Claude Code in the folder |
| `.claude/never-say-it-twice/state/` | Per-session scratch | Has its own `.gitignore` |
| Human instruction files | One line removed, only on `--replaces-line` | |

Rendered lines name why, who, when, scope and end condition in words, and end with the rule id.

### Hook map

| Event | Matcher | What it does |
|---|---|---|
| `SessionStart` | (all) | Ensure folders. End rules whose condition is met. Render. Scan for stale instructions and repeated failures. Inject the protocol and notices. Prune old state. |
| `UserPromptSubmit` | (all) | Record the turn. End rules whose condition is met. Detect decision signals and nudge. Inject `--when-prompt` rules. |
| `PreToolUse` | `Bash\|Edit\|Write\|MultiEdit\|NotebookEdit` | Approve safe `nsit` calls with session id and project root. Block enforced rules. Count breaks and escalate. Surface scoped rules once (deny with the rule). Stop commands a lesson says fail. |
| `PostToolUse` | `Bash\|Edit\|Write\|MultiEdit\|NotebookEdit\|Read` | Mark rules surfaced. Pair a fix with an earlier failure. Note recordings. Rescan after changes that can move code. |
| `PostToolUseFailure` | `Bash` | Keep the failure for the session and count it in the ledger (never for `nsit` itself). |
| `Stop` | (all) | One capture gate per turn for a missed decision or a missed lesson. |

All hooks are exec form through the `sh` wrapper, with short timeouts.

## Testing Decisions

- **Good tests drive external behaviour only:** the CLI (arguments in; output, exit code, ledger and rendered files out) and `nsit hook <event>` (event JSON on stdin; JSON on stdout and files out). They do not test private functions.
- **Pure-logic modules** (redaction, similarity, signals, conditions, command guard, scanner) get table tests through their public functions; these are deep modules with stable interfaces.
- **Every test builds a temporary project**, a git repo when needed, and sets `CLAUDE_PROJECT_DIR`.
- **Tests run on Python 3.9** (`/usr/bin/python3` on macOS) and on the newest Python available.
- **Secret oracle:** the regex list in `./check` is applied to every file the plugin writes in the redaction tests.
- **End to end:** scripted multi-session runs of real Claude Code with the `./try-plugin` flags, one scenario per job, asserting on files and on the transcript result.
- **Prior art:** none in this repo; the starter has no code.

## Out of Scope

- Model or network calls of any kind.
- Windows support (the challenge requires macOS or Linux).
- Sharing memory outside the repo (cloud sync, user-level memory).
- Editing human instruction files beyond removing the one line named in `--replaces-line`.
- Blocking writes made through Bash redirection or `sed -i` to blocked paths (Bash commands are matched by pattern only).
- A GUI or web view.

## Further Notes

- The plugin, the CLI command and the files keep one name: `never-say-it-twice` (CLI `nsit`).
- **Extensions** (tie-breakers, after the six jobs):
  - Repeated failures become an instruction request.
  - Rules never surfaced get a retirement suggestion in `nsit check`.
  - Blocks act as checks backing instructions.
  - Committed memory reaches teammates.
