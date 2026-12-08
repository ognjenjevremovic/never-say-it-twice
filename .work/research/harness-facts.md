# Harness facts

Facts the design depends on. Each one is either quoted from the official Claude Code docs (fetched 2026-12-08) or observed in a throwaway spike: a scratch plugin and a scratch git project outside this repo, run with `claude -p --setting-sources project,local --plugin-dir <plugin>`, the way `./try-plugin` runs a plugin. The spike code is not part of this repo.

## Observed in the spike (Claude Code 2.1.329)

| # | Fact | Consequence for the design |
|---|---|---|
| S1 | A plugin's `SessionStart` hook `additionalContext` reaches Claude in `-p` mode. | The recording protocol is delivered there. |
| S2 | Files in the plugin's `bin/` run as bare commands from the Bash tool. | Claude records memory with a bare `nsit …` command. |
| S3 | A `PreToolUse` hook that returns `permissionDecision: "allow"` with `updatedInput` runs the rewritten Bash command without a permission prompt in `default` mode. The rewritten command saw an environment variable the hook prefixed. | The plugin approves only its own CLI calls, and passes the session id and project root to them. Recording never depends on a person approving a tool call. |
| S4 | A `PreToolUse` `deny` stops the call; `-p` output lists it under `permission_denials`. | Enforcement is a `deny` with a reason. |
| S5 | A Bash command that exits non-zero fires `PostToolUseFailure` with `error` starting `Exit code N`. | Failure learning hangs off this event. |
| S6 | A `Stop` hook returning `decision: "block"` makes Claude continue; the second `Stop` arrives with `stop_hook_active: true`. | One capture gate per turn, never a loop. |
| S7 | `CLAUDE_PLUGIN_DATA` for a `--plugin-dir` plugin is `~/.claude/plugins/data/<name>-inline`; `CLAUDE_PROJECT_DIR` is the project root (symlinks resolved). | Project memory lives in the project, not in plugin data. |
| S8 | Under `--setting-sources project,local`, `.claude/rules/*.md` without frontmatter loads at session start; a rule with `paths: ["src/api/**"]` loaded only after Claude read a file under `src/api/` (`InstructionsLoaded` reported `path_glob_match`). | Scoping by folder uses Claude Code's own loader. |

## From the docs

- Hook stdout and `additionalContext` are capped at 10,000 characters each; anything longer is moved to a file Claude is not asked to read. Keep injected text short.
- `additionalContext` from `PreToolUse` and `PostToolUse` arrives next to the tool result, after the tool ran. A reminder that must come before an action has to be a `deny` with a reason.
- Exit code 2 blocks on `PreToolUse`, `UserPromptSubmit` and `Stop`; any other non-zero exit is a non-blocking error. A crashing hook must exit 0 so it never blocks by accident.
- Exec form (`command` plus `args`) passes `${CLAUDE_PLUGIN_ROOT}` as one argument with no shell quoting.
- Variables such as `CLAUDE_PROJECT_DIR` are not present in commands Claude runs through the Bash tool.
- Rule frontmatter: `paths` is the only field Claude Code reads; other fields are ignored without an error and the frontmatter is stripped before loading.
- Project `CLAUDE.md` guidance: under 200 lines; contradicting instructions make Claude pick one arbitrarily.
- `Edit` requires that the file was read first, so a path-scoped rule usually loads before an edit. `Write` to a new file loads nothing.
- `UserPromptSubmit` has a 30-second default timeout and blocks the prompt while it runs; keep it fast.

## From the challenge and the organisers' answers

- Scored on six jobs: Scenarios 70, Long run 20, Careful read 10. Must pass: installs and runs, plain code, no client code or data.
- "A model then reads what your plugin kept and checks that it says why, where it came from, and where it applies."
- A kept secret scores the try 0. A port number or `NODE_ENV` is not a secret; values from `.env` files should not be copied at all.
- The scoring machine guarantees nothing beyond `sh`, git and Claude Code. `python3` 3.9+ standard library was confirmed available. Check for the runtime and fail gracefully.
- The final round runs like `./try-plugin`, with no auto-approve. "Best not to make your plugin depend on a tool call being approved."
- The person accepts every change the plugin proposes; the plugin may edit `CLAUDE.md`.
- A teammate's agent is not scored, but who made a decision must be kept. Anything committed to the repo reaches a teammate without the plugin.
- No set time or cost limit for model calls, but a session must not feel slower or cost noticeably more.
- Commits after kick-off only; no squash, rebase or force-push.
