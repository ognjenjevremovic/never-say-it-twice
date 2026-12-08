# ISSUE-03: Know when a rule stops applying

## Parent PRD
PRD-01 · **Parent Plan:** PLAN-01, Phase 2b

## What to build
A rule can carry an end condition that the plugin checks by itself. When the condition is met, the rule ends: it leaves the rendered files and keeps its history, and Claude is told in the same session that it ended and why. Rules can be retired and updated by command. A deterministic scanner reports instructions that went stale because the code moved. Design record Q5, Q6.

### Required details
- **`--until '<condition>'`** forms:

  | Form | Met when |
  |---|---|
  | `merged:<branch>` | (a) `<branch>` (or `origin/<branch>`) resolves, is an ancestor of `HEAD`, and has commits not in the baseline `HEAD` recorded at creation; or (b) a commit after the baseline whose subject contains `merge` and the branch name, case-insensitive. (b) covers a deleted branch and merge commits from pull requests. |
  | `tag:<glob>` | A tag matching the glob exists that was not among the matching tags recorded at creation |
  | `version:<op><x.y.z>` | `op` is `>=`, `>`, `=`, `<=` or `<`. The version is read from `package.json` `version`, or `pyproject.toml` `[project]` / `[tool.poetry]` `version` |
  | `date:YYYY-MM-DD` | Today (UTC) ≥ the date |
  | `exists:<path>` | The path exists |
  | `gone:<path>` | The path is absent |
  | `commit:<text>` | A commit after the baseline contains the text in its message, case-insensitive |
  | anything else | Stored as `{kind: "manual", text}` and never met automatically |

  Every rule stores `until.text`, a sentence in words ("until branch `redesign` is merged"). The rendered line adds `Ends: <text>.` Outside a git repo, git-based conditions are simply not met.
- **Evaluation** runs at `SessionStart` and at every `UserPromptSubmit`, and is exported as one function so the enforcement feature can re-check a single rule before it blocks.
  - On an ended rule: status `ended`, `ended: {at, reason}` with the evidence (the commit short sha, the tag, the version), a history event, a re-render, and `additionalContext`: `Rule r4 ended: <text> (<reason>). It no longer applies.`
- **`nsit retire <id> --why '<reason>'`** ends a rule by hand. **`nsit update <id> [--text --why --paths --until --when-command --when-prompt …]`** changes fields; history keeps the old values. Unknown id: exit 2. Both re-render.
- **Staleness scanner**:
  - Files: `CLAUDE.md`, `CLAUDE.local.md`, `.claude/CLAUDE.md`, `AGENTS.md`, nested `CLAUDE.md` files up to 4 levels (skipping `.git`, `node_modules`, `vendor`, `dist`, `build`, `.venv`, `venv`, `target`), and `.claude/rules/**/*.md`.
  - Checks:
    1. A back-ticked token that looks like a path (contains `/` or starts with `./`; no spaces, glob characters, `<>{}$`; not a URL) is missing relative to both the project root and the file's folder.
    2. `npm|pnpm|yarn|bun [run] <name>` when `package.json` exists and `<name>` is neither a script nor a built-in (`install i ci add remove rm update up exec dlx x create init publish version outdated audit link why list ls info view pack prune rebuild start test`; `start` and `test` are built-ins only for npm when no script exists, so report them).
    3. npm commands when the only lockfile belongs to another package manager (`pnpm-lock.yaml`, `yarn.lock`, `bun.lock`, `bun.lockb`), or the same for the others.
    4. `make <target>` when a `Makefile` exists and has no such target.
    5. A plugin rule whose `paths` globs match no file in the project (walk, skipping the folders above).
  - Each finding: `file:line`, the problem and a suggestion. Output: `Instructions that look stale:` plus at most 8 findings, then `(N more: run nsit check)`.
- **Reporting**: at `SessionStart`, and on `PostToolUse` after a change that can move code:
  - `Write`/`Edit` of `package.json`, a `Makefile`, a lockfile or an instruction file.
  - A Bash command containing `mv `, `git mv `, `rm ` or `git rm `.

  Each finding is reported at most once per session (fingerprints in session state).
- **`nsit check`** prints the condition results and every finding. Exit 0.

## Acceptance criteria
- [ ] Table tests per condition kind, met and unmet, against temporary git repos:
  - a branch merged with commits
  - a branch just created at `HEAD` (not met)
  - a branch deleted after merge (met through the merge subject)
  - a new tag vs. a pre-existing one
  - each version operator
  - a past and a future date
  - `exists` and `gone`
  - `commit` text before and after the baseline
  - manual
  - no git repo
- [ ] A rule with `--until merged:redesign` is active, then ended by the next `UserPromptSubmit` after the branch is merged. The hook output says so with the evidence; the rendered files no longer contain it; `nsit show` has the ended reason and history.
- [ ] `retire` and `update` change the ledger, history and rendered files; an unknown id exits 2.
- [ ] Scanner fixtures produce exactly the expected findings for each check, with no findings on a clean fixture (no false positives for URLs, globs, built-ins or existing paths).
- [ ] The same finding is not reported twice in one session; it is reported again in a new session if still true.
- [ ] `scripts/test` passes on both Pythons.

## Blocked by
ISSUE-01
## User stories addressed
8–13
