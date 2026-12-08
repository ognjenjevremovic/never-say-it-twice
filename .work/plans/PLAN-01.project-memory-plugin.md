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

Updated as work lands.

| Issue | Branch | State |
|---|---|---|
| 01 | `feat/01-foundation` | not started |
