# ISSUE-04: Stop a rule being broken again

## Parent PRD
PRD-01 · **Parent Plan:** PLAN-01, Phase 2c

## What to build
A rule can name the action that breaks it.
- **"Never" rules** block that action from the start.
- **Detected rules** remind on the first break and block from the second. The escalation is recorded in the ledger and shown in the rendered rule.

Every block names the rule, its reason, who agreed it and when, and how to update or retire it. A rule with an end condition stops blocking the moment the condition is met. Design record Q8.

### Required details
- **Options**: `--block-command '<regex>'` (repeatable, or comma-free single regex per flag), `--block-paths 'glob[,…]'` and `--detect-command '<regex>'`, stored under `enforce`. With `--block-*`, `mode` is `block`; with only `--detect-command`, `mode` is `remind` and `breaks` is 0. An invalid regex or glob exits 2. Globs use the same matcher as folder scopes (ISSUE-02). If ISSUE-02 is not merged yet, add the glob matcher as its own module and let the later merge keep one copy.
- **`PreToolUse` Bash** (never for `nsit` commands, so Claude can always retire a rule):
  - For each active rule, re-check its end condition first (ISSUE-03's single-rule check, when present). An ended rule does not block.
  - A `block_commands` match, or a `detect_commands` match on a rule in `block` mode, means deny. The reason:
    > Blocked by project memory rule r3: <text> Why: <why> (<by>, <date>). [Blocked since <date> after <n> breaks.] If the rule is wrong or over: nsit update r3 … or nsit retire r3 --why '…'.
  - A `detect_commands` match on a rule in `remind` mode: `breaks += 1`, history `broken` (with the redacted command). If `breaks >= 2`, switch to `block` mode, add history `escalated`, and deny with the reason above plus "It was broken twice, so it is now blocked." Otherwise allow, with `additionalContext`:
    > This command breaks project memory rule r3: <text> Why: <why>. One more break and it will be blocked.
- **`PreToolUse` `Write`/`Edit`/`MultiEdit`/`NotebookEdit`**: a `file_path` inside the project matching `block_paths` means deny, with the same reason format.
- **Rendering**: a rule in `block` mode adds `Enforced: <what> is blocked.`, naming commands or paths in words, e.g. "`npm` commands" when the regex is simple, otherwise the regex in back-ticks. A detected rule in `remind` mode adds nothing.
- All break counts persist in the ledger, so a break in session 1 and a break in session 2 escalate.

## Acceptance criteria
- [ ] A rule with `--block-command '\bnpm\b'` denies `npm install x` and passes `pnpm install x`. The reason contains the id, text, why, author and date, plus retire and update instructions.
- [ ] A rule with `--detect-command '\bnpm\b'`: the first break is allowed with the reminder; the second (also in a new session) is denied. The ledger shows two `broken` events, one `escalated` event and `mode: block`; the rendered line says it is enforced.
- [ ] `--block-paths 'src/checkout/**'` with `--until merged:redesign` denies an `Edit` of `src/checkout/a.ts`. After the branch is merged, the same `Edit` is allowed and the rule is ended.
- [ ] `nsit retire r3 --why '…'` is never blocked by any rule.
- [ ] Commands and paths that do not match are never touched; a rule that is not active never blocks.
- [ ] `scripts/test` passes on both Pythons.

## Blocked by
ISSUE-01 (uses ISSUE-03's single-rule condition check when merged; tests for the condition interplay land with whichever issue merges second)
## User stories addressed
27–30
