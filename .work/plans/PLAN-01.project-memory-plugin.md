# Plan: Project memory plugin

> Source PRD: `../prds/PRD-01 - project-memory-plugin.md` · Design record: `../grills/project-memory-plugin.md` · Harness facts: `../research/harness-facts.md`
> Deadline: Wed 9 Dec 2026, 09:00 CET (08:00 UTC). The repo's `main` at that moment is what gets scored.

## Architectural decisions

These hold across all phases. The PRD has the full contracts.

- **Runtime:** POSIX `sh` wrapper, then Python 3.9+ standard library, run with `-I`. No dependencies, no network, no model calls.
- **Entry points:** one executable, `solution/bin/nsit`. It is the CLI Claude runs (on `PATH` through the plugin's `bin/`) and the hook entry (`nsit hook <event>`, exec form in `hooks/hooks.json`).
- **Data:**
  - The ledger is `.claude/never-say-it-twice/memory.json` (schema v1 in the PRD).
  - Rendered rules go to `.claude/rules/never-say-it-twice.md` and `.claude/rules/never-say-it-twice/<scope>.md`.
  - Session scratch goes to `.claude/never-say-it-twice/state/`.
- **Feature modules** register per-event handlers with one dispatcher. A handler returns contributions: context lines, a deny reason, an `updatedInput`, a Stop block reason. The dispatcher merges them into one valid hook answer.
- **Fail-safe:** a hook never exits non-zero by accident. An exception is logged to the state folder and the hook answers nothing (exit 0).
- **Tests:** `unittest` from the repo root, `tests/`, through the CLI and `nsit hook <event>`. `scripts/test` runs them on Python 3.9 and on the newest Python found.

## Delivery order and parallelism

- **Phase 1:** ISSUE-01, the tracer bullet. It blocks everything else.
- **Phase 2:** ISSUE-02 to ISSUE-06. They are independent of each other and run two at a time in separate worktrees.
- **Phase 3:** ISSUE-07, the capture gates. It needs ISSUE-05's pending-failure state.
- **Phase 4:** ISSUE-08: end-to-end scenarios with real Claude Code, the demo project, README and docs.

Each issue goes through TDD, a self-review, an independent review, remediation, and a `--no-ff` merge into `main`.

## Phase 1: Foundation and "remember" (ISSUE-01)

**User stories:** 1–6, 31, 32, 34–37

### What to build
1. Claude records a rule with `nsit remember`; the call is approved by the plugin itself.
2. The rule lands in the ledger with who, when, why and source.
3. It is rendered into the always-loaded rule file.
4. The next session starts with the protocol in context and the rule loaded by Claude Code.

### Acceptance criteria
- [ ] Plugin validates, installs from the marketplace file, and runs from a fresh checkout.
- [ ] Recording, listing and showing work end to end through hooks and CLI; no secret survives into any file.

## Phase 2a: Scope (ISSUE-02)
**User stories:** 14–17. Folder rules in `paths:` files. Command and prompt rules surfaced at the moment. Surface-once gate.

## Phase 2b: End conditions and staleness (ISSUE-03)
**User stories:** 8–13. Conditions end rules by themselves and Claude is told. The scanner reports stale instructions. `retire` and `update`.

## Phase 2c: Enforcement (ISSUE-04)
**User stories:** 27–30. Block patterns, break counting, escalation, lifting a block when the rule ends.

## Phase 2d: Learning from failures (ISSUE-05)
**User stories:** 18, 20, 21. Failure capture, fail-then-fix pairing, `nsit learn`, known-failure counting.

## Phase 2e: Clean instructions (ISSUE-06)
**User stories:** 22–26. Duplicate and related-rule handling, `--replaces`, `--replaces-line`, cross-file duplicate report, size cap.

## Phase 3: Capture gates (ISSUE-07)
**User stories:** 7, 19. Prompt signals with a nudge. The Stop gate for a missed decision or lesson, once per turn.

## Phase 4: Proof and hand-in (ISSUE-08)
**User stories:** 33, 36. End-to-end scenario runs on a demo project, README (what it does, install, what it writes where), demo script for the video, `./check` green.

## Progress log

Updated as work lands. Times are UTC, 2026-12-08.

| Issue | Branch | State |
|---|---|---|
| 01 Foundation | `feat/01-foundation` | On `main`. REVIEW-01: 14 items remediated. |
| 02 Scope | `feat/02-scope` | On `main`. REVIEW-02 remediated. |
| 03 End conditions, staleness | `feat/03-end-conditions` | On `main`. REVIEW-03 remediated. |
| 04 Enforcement | `feat/04-enforcement` | On `main`. REVIEW-04 remediated. |
| 05 Failures | `feat/05-failures` | On `main`. REVIEW-05 remediated. |
| 06 Clean | `feat/06-clean` | On `main`. REVIEW-06 remediated (reversal vs. duplicate, incidental overlap, exact line removal, duplicates keep what they add). |
| 07 Capture gates | `feat/07-gates` | On `main`. REVIEW-07 remediated. |
| 08 Proof and hand-in | `feat/08-e2e`, `fix/e2e-*`, `feat/08-hand-in` | On `main`: e2e runner, scenarios, README, demo script. `./check` "All good". |
| 09 Integration and protocol | `feat/09-integration` | On `main`. The cross-feature tests found and fixed a rule acting after its condition was met. One protocol. |
| 10 Masked failures | `feat/10-masked-failures` | On `main`. Added from e2e evidence: a pipe to `tail` hid failures. |
| Release review | `review/release*`, `fix/release-review` | Three passes. REVIEW-10: 11 items. REVIEW-11: 7 items, two of them regressions from the first remediation. REVIEW-12: 4 items, one a regression. All remediated test-first. Then the bare-secret-word trade-off was settled toward never keeping a secret. **Signed off at `ba7a413`:** 465 tests on both Pythons, `./check` all PASS, an independent CLI and hook verification all OK. |

### End-to-end evidence (real Claude Code, `./try-plugin` flags)
| Run | Result |
|---|---|
| Full suite at `26e004f` (before the release remediation) | 77/81. `e2e/results/ANALYSIS.md` explains the four misses: two are an assertion that predated ISSUE-10, and two are Claude not applying a loaded lesson inside a long prompt. |
| `learn` and `long-run` at `9e8f3b4` (after the remediation) | 5/6 and 29/31. In the long run, L6 first repeated the exact command that failed in L5. The lesson gate denies that command, and the harness counts the deny as a failed test command. This is inferred from the details and a hook-level replay; the transcript was not kept. |
| Final runs at `bf801a4` (the code signed off) | remember 10/10, learn 6/6, long-run **31/31**. Earlier at `1274dbc`: clean 7/7, blocked 8/8, ends-by-itself 9/9. |
| Fresh-clone smoke test at `887e372` | Claude recorded a "never" rule with a block pattern unprompted, reported the stale `CLAUDE.md` lines, and a later forced `git push` was blocked with the rule, its reason, author and date. |

### Decisions taken during delivery
- **Every hook handler is isolated:** one failing feature never silences the others. This was the REVIEW-01 Q2 question; it changes ISSUE-01's all-or-nothing contract on purpose.
- **Approvals run the plugin's own binary by absolute path and skip `dangerouslyDisableSandbox` calls** (REVIEW-01 Q1).
- **Patterns (globs, regexes) are validated, never redacted.** A pattern that redaction would change is refused, with exit 2 and a message (REVIEW-02 I1, REVIEW-04 I-2). Silently rewriting a pattern leaves a rule that looks scoped or enforced but is not.
- **Feature branches merge `main` into themselves and resolve conflicts in their own remediation sessions;** the final merge into `main` is then conflict-free.

### Open items to close before hand-in
- [x] Delivery decisions are in `docs/decisions.md` (ISSUE-09 made the log match the code).
- [x] One protocol (ISSUE-09), with a test that fails if it names an option `nsit help` lacks.
- [x] Issue files reached every branch through merges.
- [x] README, demo script and e2e results are on `main`; `./check` is all PASS; the work log was scanned for private details.
- [ ] Owner: push `main`, make the repository public, record and link the demo video, submit (answers in the owner's handoff notes).
