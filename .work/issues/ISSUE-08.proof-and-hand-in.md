# ISSUE-08: Proof and hand-in

## Parent PRD
PRD-01 · **Parent Plan:** PLAN-01, Phase 4

## What to build
- **Proof with real Claude Code:** scenario scripts that run the plugin the way the final round does (`./try-plugin` flags) over several sessions per job, on fresh copies of a small demo project made for this purpose, and assert on the files and the transcripts.
- **Hand-in material:**
  - the README (what the plugin does, how to install it, what it writes where, how it decides, requirements, limits, development);
  - the public decision log;
  - a demo script for the owner's video;
  - `./check` green.

### Required details
- **`e2e/`**:
  - A demo-project template: a small Node project with `package.json` scripts, a `pnpm-lock.yaml`, `src/api/`, `src/web/`, `src/checkout/`, and a `CLAUDE.md` with one deliberately stale line.
  - A runner that copies it to a temporary folder, runs `git init`, and plays sessions with `claude -p --output-format stream-json --verbose --setting-sources project,local --plugin-dir <absolute solution>`, with `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false` and `--permission-mode acceptEdits`.
  - One scenario per job, plus a short long-run (5+ sessions mixing jobs). Assertions on the ledger, the rendered files and the tool calls in the stream.
  - Results are written to `e2e/results/<date>.md` (committed) with pass/fail per assertion.
  - The runner is opt-in (it costs Claude usage) and never part of `scripts/test`.
- **README**: replaces the challenge brief (`./check` fails while the first line is the brief's).
  - It covers: the six jobs and how each works; install (`/plugin marketplace add <owner>/<repo>` then `/plugin install never-say-it-twice@never-say-it-twice`, and `claude --plugin-dir`); requirements (`python3` 3.9+, git; what happens without them); every file written and whether to commit it; the commands; "no network, no model calls"; secrets handling; limits; the team-sharing note; extensions; development (tests, e2e, `./check`).
  - Leave a placeholder for the video link.
- **`docs/decisions.md`**: the locked decisions, the variants rejected and why, in at most 150 lines.
- **`docs/demo-script.md`**: a 3-minute screen-recording script on the demo project, showing something caught, what the plugin kept, and where it went.

## Acceptance criteria
- [ ] Every scenario passes on at least one full run (results committed). Failures found on the way are fixed through the owning feature's tests first.
- [ ] `./check` prints no FAIL.
- [ ] README states what is written where, and matches the code (each path checked).
- [ ] A fresh clone installs from the marketplace file: `claude plugin validate .` at the root and `solution` both pass.

## Blocked by
ISSUE-01 to ISSUE-07
## User stories addressed
33, 36
