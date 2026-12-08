# ISSUE-10: Learn from failures that a pipe hides

## Parent PRD
PRD-01 · **Parent Plan:** PLAN-01. Added from end-to-end evidence.

## Why
In real runs, Claude runs test and build commands as `npm test 2>&1 | tail -30`. A pipeline's exit status is the last command's (`tail`), so a failing test run exits 0. `PostToolUseFailure` never fires, and the fail-then-fix lesson is never paired. The lesson then gets a `chat` source instead of the failed command. Job 4 ("when something fails, remember how the project really works") depends on seeing the failure.

## What to build

### Masked-failure detection
In `PostToolUse` for Bash, treat a successful call as a failure when both hold:
- **The status was masked.** The command is a pipeline whose last stage is a filter (`tail`, `head`, `grep`, `less`, `more`, `cat`, `tee`, `sed`, `awk`, `sort`, `uniq`, `wc`, `cut`), or it ends in `|| true` or `; true`, and the first project command in it is not one of the trivial commands that ISSUE-05's relatedness ignores.
- **The output shows a failure,** through one of these conservative markers:
  - a test summary with a non-zero failure count (`# fail N`, `N failed`, `N failing`, `Tests: … N failed`, `FAILED (failures=N`, `errors=N`), with N > 0;
  - `npm ERR!`, `ERR_PNPM_`, `error Command failed with exit code`;
  - a line starting `Error:` or containing `Traceback (most recent call last)`;
  - `command not found`;
  - `ELIFECYCLE`;
  - `Cannot find module`;
  - `SyntaxError:`.

### What a masked failure does
It goes through the same path as a real failure: session `pending_failures`, the ledger failure count, the "known lesson" context, and pairing with a later related success. The signature is the first marker line, cut and redacted.

### Never
- Treat a command as failed when its output merely mentions a marker inside passing output (`# fail 0`, `0 failed`).
- Treat the plugin's own commands as failures.

## Acceptance criteria
- [ ] Table tests, at least 16 cases, of masked and not-masked commands with outputs. Must include `npm test 2>&1 | tail -30` with `# fail 1` (failure), the same with `# fail 0` (not a failure), `pnpm build | head` with `ERR_PNPM_` (failure), `grep foo file | wc -l` (never), and `npm test || true` with `1 failing` (failure).
- [ ] A hook-level behaviour test: a masked failing `npm test 2>&1 | tail -30`, then `npm run test:ci 2>&1 | tail -30` with passing output, leaves a pending lesson. A following `nsit learn` records a lesson with `source.type == "failure"`.
- [ ] No change to the behaviour for unmasked commands. The whole suite stays green on both Pythons.

## Blocked by
ISSUE-05 (on `main`), ISSUE-09 (in progress; merge `main` when it lands)

## User stories addressed
18, 19, 20
