# never-say-it-twice

A Claude Code plugin that gives Claude a project memory. When you agree something in passing ("use pnpm, not npm: npm broke our lockfile"), Claude records it through one command, `nsit`. The plugin stores it with who said it, when, why and where it came from. It then writes the rule into the rule files Claude Code already loads, so the next session knows it. Rules can end by themselves, apply only in one folder or moment, replace the line they outdate, and turn into blocks when broken. Python 3.9 standard library, no network, no model calls.

## The six jobs

| Job | How it works | Command or file |
|---|---|---|
| Remember what was agreed, and why | Claude records a decision as soon as it is said. Each rule keeps its text, the reason (or "reason not given", never an invented one), who (default: `git config user.name`), the date, the source and an optional quote. It comes back in every later session because Claude Code loads the rule file at start. | `nsit remember`, `.claude/rules/never-say-it-twice.md` |
| Know when a rule stops applying | `--until` ends a rule on a condition the plugin can check: `merged:<branch>`, `tag:<glob>`, `version:>=x.y.z`, `date:`, `exists:`, `gone:`, `commit:<text>`. Conditions are checked at session start, before every prompt, and again just before a rule blocks or is shown. A deterministic scanner reports instruction lines that went stale: missing paths, removed package scripts and `make` targets, npm commands in a pnpm/yarn/bun project, folder rules whose folder is gone, near-duplicate lines. | `--until`, `nsit check` |
| Apply a rule only where it belongs | `--paths` renders the rule into a folder file with `paths:` frontmatter, which Claude Code itself loads only when it works in that folder. `--when-command` and `--when-prompt` rules are shown by hooks before a matching command or next to a matching prompt. The first matching command in a session, or the first write into a scoped folder whose file has not loaded, is denied once with the rule, so Claude retries knowing it; a prompt rule arrives as context. | `--paths`, `--when-command`, `--when-prompt`, `.claude/rules/never-say-it-twice/<scope>.md` |
| Learn from what went wrong | The plugin notes a failed command, including one whose exit status a pipe to `tail` or `head` hides. When a related command then works, it asks Claude to record the lesson. A command a lesson says fails, or a related one that does not yet carry the fix (`TZ=UTC`, `test:ci`), is stopped once per session with the lesson, and a command that failed in two sessions with no lesson is reported at session start. | `nsit learn` |
| Keep the instructions clean | A rule with the same words and the same direction confirms the existing one instead of adding a copy. A related rule is refused until Claude says `--replaces <id>`, `--replaces-line <file>:<line>` (removes an outdated hand-written line from `CLAUDE.md` and keeps it in the rule's history), or `--force-new`. Above 30 always-on rules, session start asks for a merge. | `--replaces`, `--replaces-line` |
| Stop a rule being broken again | `--block-command` and `--block-paths` block matching Bash commands and writes from the start. `--detect-command` reminds on the first break and blocks from the second, across sessions. Every block names the rule, why, who and when, and how to update or retire it. | `--block-command`, `--block-paths`, `--detect-command` |

A block, as Claude sees it:

```
Blocked by project memory rule r3: Never run git push from this repo. Why: the owner pushes after review (Ognjen Jevremovic, 2026-12-08). If the rule is wrong or over: nsit update r3 … or nsit retire r3 --why '…'.
```

## Install

From this repository's marketplace, inside Claude Code:

```
/plugin marketplace add ognjenjevremovic/never-say-it-twice
/plugin install never-say-it-twice@never-say-it-twice
```

To try it without installing, start Claude Code with the plugin folder:

```sh
claude --plugin-dir /full/path/to/solution
```

Requirements:

- `python3` 3.9 or later on `PATH`. Without it, or with an older one, the plugin turns itself off: the session starts with one message, `never-say-it-twice is off: it needs python3 3.9 or later.`, and no hook ever fails.
- git. Rules record the git user as `by`, and `merged:`, `tag:` and `commit:` conditions read git history. Outside a git repository those conditions are never met; without a git user name, `by` is "the person" unless `--by` is given.
- macOS or Linux (file locking uses `fcntl`).

## What it writes, and where

Everything is inside the project. Nothing goes to your home folder or the plugin folder: started in the home folder itself, the plugin keeps the ledger but writes no rule file into `~/.claude/rules/`, and says so at session start.

| Path | What is in it | Commit it? |
|---|---|---|
| `.claude/never-say-it-twice/memory.json` | The ledger: every rule with id, text, why, by, created, source, scope, end condition, enforcement, status and history (created, confirmed, updated, ended, replaced lines). Changed only through `nsit`. | Yes. Teammates with the plugin get history, end conditions and enforcement. |
| `.claude/rules/never-say-it-twice.md` | The always-loaded rules, one line each, rendered from the ledger. Marked "Do not edit by hand". | Yes. Claude Code loads it for anyone, with or without the plugin. |
| `.claude/rules/never-say-it-twice/<scope>.md` | One file per folder scope, with `paths:` frontmatter, loaded by Claude Code only in those folders. Removed when no active rule needs it. | Yes. |
| `.claude/never-say-it-twice/state/` | Scratch: `sessions/<session id>.json` (per-session failures, pending lessons, what was shown; pruned after 7 days), `errors.log` (hook errors, one redacted line each), `memory.lock`, `sessions.lock`. | No. The plugin writes `state/.gitignore` containing `*`. |
| `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, `.claude/rules/*.md` | Changed only by `--replaces-line`, which removes the one named line and keeps its text in the rule's history. | Your files; commit as usual. |

The plugin reads `CLAUDE.md` files, `AGENTS.md`, `.claude/rules/`, `package.json`, `pyproject.toml`, `Makefile` and lockfile names to find stale lines and to check `version:` conditions.

## Commands

Claude Code puts the plugin's `bin/` on the Bash tool's `PATH`, so in a session Claude runs `nsit …` directly, and you can ask it to. From a terminal, run the wrapper by its path inside the project: `/full/path/to/solution/bin/nsit list`.

| Command | Example |
|---|---|
| `remember` | `nsit remember 'Use pnpm, not npm, to add packages.' --why 'npm rewrote the lockfile and broke CI'` |
| `learn` | `nsit learn 'Run the tests with npm run test:ci.' --why 'npm test fails outside UTC'` |
| `retire` | `nsit retire r4 --why 'CI now refuses direct pushes'` |
| `update` | `nsit update r2 --why 'bad input reached the database'` |
| `list` | `nsit list` (active rules; `--all` adds ended and replaced ones) |
| `show` | `nsit show r1` (the full JSON record, with history) |
| `check` | `nsit check` (end conditions, and instructions that look stale) |
| `help` | `nsit help` (every subcommand and option) |

Options for `remember` and `learn` (`update` takes the scope, end and enforcement ones too):

| Option | Effect |
|---|---|
| `--why REASON` | The reason given, or `'reason not given'` (required) |
| `--by WHO`, `--quote WORDS` | Who said it (default: git `user.name`; for `learn`, `Claude`, or `Claude (learned from a failed command)` when the lesson explains a failure); their own words |
| `--until CONDITION` | `merged:<branch>`, `tag:<glob>`, `version:>=x.y.z`, `date:YYYY-MM-DD`, `exists:<path>`, `gone:<path>`, `commit:<text>`; anything else stays as text and is retired by hand |
| `--paths GLOBS` | Only in these folders, e.g. `'src/api/**'` |
| `--when-command REGEX`, `--when-prompt WORDS` | Shown before a matching Bash command, or next to a prompt with these words |
| `--block-command REGEX`, `--block-paths GLOBS` | Block matching commands, or writes to matching files |
| `--detect-command REGEX` | Remind on the first matching command, block from the second |
| `--replaces ID`, `--replaces-line FILE:LINE`, `--force-new` | Replace an earlier rule, remove an outdated hand-written line, or keep both |
| `--failed COMMAND` | (`learn` only) the failed command the lesson explains, as it ran in this session |

A related rule is refused with exit status 3 and the lines it touches, for example:

```
Refused: the new rule touches these lines in the instruction files:
CLAUDE.md:14: - Use yarn to add packages.
If the new rule outdates a line, run again with --replaces-line <file>:<line> (the plugin removes that line and keeps it in the rule's history), or --force-new.
```

## How it decides

- **Claude decides what is worth keeping; code keeps it.** At session start the plugin tells Claude, in under 1,800 characters, when to record and how to call `nsit`. A nudge goes next to a prompt that reads like a decision. A Stop hook asks once per turn when a decision said outright ("from now on", "we decided", "never run …") or a fail-then-fix was left unrecorded.
- **The plugin approves only its own exact command.** Its `PreToolUse` hook approves a bare `nsit` call with no pipes, chaining, redirection, `$` or back-ticks outside single quotes. It rewrites the call to run the plugin's own `bin/nsit` by absolute path, with the session id. Anything else, including a request to disable the sandbox, goes through the normal permission flow.
- **No network and no model calls.** The plugin makes no network requests and calls no model; the manifest declares no network hosts. The only program it starts is `git`. Everything it decides is plain code: string matching, regexes, globs, git queries.
- **Secrets.** Every string the plugin writes (ledger, rule files, session state, error log) passes one redaction function first, redacting before capping so a secret is never cut in half and half kept. Keys, tokens, bearer headers, URLs with passwords, private-key blocks and a value said after a secret word ("the password is …"; a few prose words such as "valid" or "expired" stay) become `[redacted]`. Scope and block patterns and `--when-prompt` words are never rewritten: one that redaction would change is refused. `.env` files are never read.
- **A hook never breaks your session.** Each feature runs on its own; an error goes to `state/errors.log` and that feature's contribution is skipped.

## Sharing with a team

Commit `memory.json` and the files under `.claude/rules/`. A teammate without the plugin still gets every active rule, because Claude Code loads `.claude/rules/` on its own, including the folder-scoped files. What needs the plugin: recording new rules, end conditions, blocks and reminders, surfacing by command or prompt, failure lessons and the stale-instruction checks.

## Limits and known trade-offs

- A false positive of the Stop gate costs one short extra turn. Only decisions said outright arm it; a decision mentioned in passing ("we decided on Redis last week") still does.
- Showing a scoped rule before the first matching action costs one retried tool call per rule per session.
- A block pattern Claude writes can over-block. Every block says how to update or retire the rule.
- When a block and a scoped-rule reminder hit the same call, only the block is shown, and the scoped rule counts as shown.
- End conditions that no form fits stay as text and must be retired by hand.
- A squash merge does not end a `merged:<branch>` rule: it leaves neither the branch's commits nor a merge subject. Retire the rule by hand, or use `commit:<text>`.
- Rules are recorded only when Claude records them. The nudge and the Stop gate make that likely, not certain.
- The ledger is one JSON file: two branches that both record rules both change it, and git may ask you to merge it.

The decisions behind these, and the variants rejected, are in `docs/decisions.md`.

## Extensions

Beyond the six jobs:

- A command that keeps failing becomes a lesson, not only what the person types, and a command that failed in two sessions with no lesson is reported.
- A "never" rule kept without enforcement gets a suggested `--block-command` line to enforce it.
- `nsit retire` and `nsit list --all` keep ended rules with their history, so "why did we stop doing that?" has an answer.

## Development

- `scripts/test`: the behaviour tests on Python 3.9 (`/usr/bin/python3`) and the newest `python3`, then `shellcheck solution/bin/nsit` and `claude plugin validate solution` when installed.
- `e2e/run.py`: scenarios with real Claude Code on copies of the demo project in `e2e/template/`. Opt-in, because it costs Claude usage; `e2e/run.py --dry-run` shows the plan for free. Results are in `e2e/results/`; see `e2e/README.md`.
- `./try-plugin <folder>`: Claude Code in another project with only this plugin loaded.
- `./check`: the checks before hand-in.

Layout: `solution/` is the plugin (manifest, `hooks/hooks.json`, `bin/nsit`, the `lib/nsit` package); `tests/` the tests; `e2e/` the scenarios; `docs/` the decision log and the demo script.

## Demo video

https://www.youtube.com/watch?v=8ZeeEqoSbFw

## License

MIT, see `LICENSE`.
