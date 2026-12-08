# ISSUE-02: Apply a rule only where it belongs

## Parent PRD
PRD-01 (`../prds/PRD-01 - project-memory-plugin.md`)
## Parent Plan
PLAN-01, Phase 2a (`../plans/PLAN-01.project-memory-plugin.md`)

## What to build

A rule can be scoped:
- **To folders** (`--paths`): rendered into a file Claude Code loads only in those folders.
- **To a moment** (`--when-command <regex>`): surfaced before the first matching Bash call in a session.
- **To a kind of task** (`--when-prompt <words>`): surfaced next to a matching prompt.

Before the first `Write`, `Edit`, `MultiEdit` or `NotebookEdit` into a scoped folder in a session, the folder's rules are surfaced too, unless Claude Code already loaded them through a `Read`. Design record Q3, Q7.

### Required details
- **`--paths 'glob[,glob…]'`**:
  - Globs are relative to the project root; reject absolute paths and `..` (exit 2).
  - Rules with the same set of globs share one file: `.claude/rules/never-say-it-twice/<slug>.md`.
  - The slug is lowercase `[a-z0-9-]`, at most 48 characters, plus `-` and 6 hex characters of a hash of the sorted globs.
  - The file has YAML frontmatter `paths:` as a list of double-quoted globs, the generated-file header comment, a heading `# Project memory for <globs>`, and the same line format as the always-on file plus `Applies to: <globs>.`
  - Rules with paths never appear in the always-on file.
  - Files for scopes with no active rules are removed. Remove the folder when empty.
- **`--when-command '<regex>'`**: compiled with Python `re` and rejected with exit 2 if invalid. **`--when-prompt 'word[,word…]'`**: case-insensitive whole-word or phrase match.
  - Rules with only these scopes are kept in the ledger and not rendered into any file.
  - `nsit list` shows every rule's scope in words.
- **Glob semantics**, matching Claude Code's rule examples:
  - `*` does not cross `/`.
  - `**` crosses folders; `**/` also matches zero folders.
  - `{a,b}` braces are supported.
  - A pattern without `/` matches at any depth (as `**/pattern`).
  - Matching is on the path relative to the project root.
- **Surface-once gate** (`PreToolUse`):
  - **Bash:** for active rules whose `when-command` matches the command and that were not yet surfaced in this session, deny once. The reason is `Project memory for this command (shown once per session):`, each rule line, then `If the command already follows it, run it again unchanged.` Mark them surfaced. `nsit` commands never trigger the gate.
  - **`Write`/`Edit`/`MultiEdit`/`NotebookEdit`:** if `file_path` (made relative to the root; ignore files outside the project) matches folder rules not surfaced in this session, deny once with those rule lines and the same last sentence. Mark them surfaced.
  - **`Read`** (`PostToolUse`) of a matching file marks its folder rules surfaced (Claude Code loaded the file) and never denies.
- **`UserPromptSubmit`**: active rules whose `when-prompt` matches and that were not surfaced in this session go out as `additionalContext`: `Project memory for this kind of task:` plus their lines. Mark them surfaced.
- Surfaced ids live in the session state.

## Acceptance criteria
- [ ] `--paths 'src/api/**'` renders a file whose frontmatter Claude Code accepts (`paths:` list) and whose lines say where they apply. The always-on file does not contain the rule. Two rules with the same globs share a file; ending the last one removes the file.
- [ ] Glob table tests (at least 12 cases) cover `*`, `**`, `**/`, braces, bare file names and dot-files.
- [ ] `when-command` rule: the first matching Bash `PreToolUse` in a session is denied with the rule line; the second identical call in the same session is not; a new session denies once again. Non-matching commands and `nsit` commands pass.
- [ ] `Write` of a new file under a scoped folder is denied once with the rule lines. After a `Read` (`PostToolUse`) of a file in that folder, an `Edit` there is not denied.
- [ ] `when-prompt` rule is injected on a matching prompt once per session, never on others.
- [ ] Invalid regex or glob input exits 2 and stores nothing.
- [ ] `scripts/test` passes on both Pythons.

## Blocked by
ISSUE-01
## User stories addressed
14, 15, 16, 17
