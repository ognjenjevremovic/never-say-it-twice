# ISSUE-09: Integrate the features and consolidate the protocol

## Parent PRD
PRD-01 · **Parent Plan:** PLAN-01 (added during Phase 2: the features were built in parallel worktrees, so one slice owns their integration)

## What to build

### 1. Merge the reviewed feature branches into `main`
Merge each one with `git merge --no-ff`; never rebase, squash or force.
- Resolve conflicts by keeping one copy of every shared module: one glob matcher (`nsit.globs.matches`), one renderer hook for extra sentences, and one protocol.
- Re-run the whole suite after every merge.

### 2. Cross-feature behaviour tests
The features must work together:
- **End condition plus block:** a `--block-paths` rule with `--until merged:<branch>` blocks until the merge and stops blocking after it. The rule ends, and Claude is told.
- **Scope plus enforcement:** a folder rule with `--block-paths` on the same folder blocks writes there. The surface-once gate does not deny first with a different message.
- **Lesson plus block:** `nsit learn … --block-command '<the failing command>'` blocks the failing command with the lesson as the reason.
- **Order of `PreToolUse` contributions:** one deny with all reasons joined, and no approval, if any feature denies a non-`nsit` command.

### 3. One protocol for the session-start text
It replaces the per-feature paragraphs, and is at most 1,800 characters. It is written as facts and usage, not as system commands. It covers:
- where kept rules load from (the always-on file, and folder files that load in their folders);
- when to record: a decision, preference, convention, name or correction, even in passing, at once;
- that `nsit` runs as its own Bash command (never chained with `;`, `&&` or pipes), with single quotes;
- `nsit remember '<rule>' --why '<their reason, or: reason not given>'`;
- the scope options, with one example each: `--paths`, `--when-command`, `--when-prompt`;
- the end condition forms: `--until 'merged:<branch>' | 'tag:<glob>' | 'version:>=x.y.z' | 'date:YYYY-MM-DD' | 'exists:<path>' | 'gone:<path>' | 'commit:<text>'`;
- the enforcement options: `--block-command`, `--block-paths` for "never" rules, and `--detect-command` to catch breaks;
- `--replaces <id>` for an earlier rule, `--replaces-line <file>:<line>` for a hand-written line it outdates, `--force-new`;
- `nsit learn '<what works>' --why '<what failed>'` after a failure is solved;
- `nsit retire <id> --why '…'`, `nsit list`, `nsit help`.

Each option the protocol names must exist on `main` when this issue closes.

### 4. Documentation
Update `docs/decisions.md` with every decision the reviews changed:
- handler isolation;
- the absolute binary path in approvals;
- the surface-once heading for folders;
- the rendered sentence order.

## Acceptance criteria
- [ ] `main` contains every reviewed feature branch, with merge commits, and `scripts/test` passes on both Pythons after each merge.
- [ ] Exactly one glob matcher module and one protocol source exist (`grep` evidence in the report).
- [ ] The four cross-feature behaviours above have behaviour tests through `nsit hook` and pass.
- [ ] The protocol is at most 1,800 characters, names only options that exist, and a test fails if an option it names disappears from `nsit help`.
- [ ] `docs/decisions.md` matches the code.

## Blocked by
The feature branches being merged (02 to 07), each after its review and remediation.

## User stories addressed
All of 1–30, where they interact.
