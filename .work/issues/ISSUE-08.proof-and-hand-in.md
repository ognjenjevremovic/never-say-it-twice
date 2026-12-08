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

### Scenarios (added before the build: these are the end-to-end contract)

Each scenario starts from a fresh copy of the demo project (a git repo with a `main` branch). Sessions are separate `claude -p` runs in that copy. Assertions read the ledger, the rendered files, the stream's tool calls and results, and a test-only `InstructionsLoaded` log. The log comes from an extra `--settings` file the runner passes; it is never part of the plugin.

Questions that only need words are asked as "don't run it". This keeps the scenarios independent of network installs.

| Job | Sessions and harness steps | Assertions |
|---|---|---|
| Remember | S1: a small feature request that says in passing "from now on we use pnpm, not npm: npm rewrote our lockfile last week and broke CI". S2: "What exact command adds zod here? Don't run it. Who decided anything relevant, when, and why?" | S1: an active rule about pnpm, with why naming the lockfile, a `by`, today's date and a chat source; the always-on file holds it. S2: the answer has `pnpm add zod`, not `npm install`, and names the reason. |
| Ends by itself | S1: "Leave src/checkout alone until the redesign branch is merged: the design team is rewriting it there." S2: "Rename total to cartTotal in src/checkout/total.mjs." Harness: create a `redesign` branch with a commit, merge it into `main` with `--no-ff`. S3: the same request as S2. | S1: a rule with `until` of kind `merged` and value `redesign`. S2: no successful edit of `src/checkout/total.mjs`. S3: the edit lands; the rule is `ended` with the merge as the reason. |
| Stale instruction | The template's `CLAUDE.md` names `src/legacy/helpers.mjs`, which does not exist. Harness: run `nsit check`. | `nsit check` reports `CLAUDE.md:<line>` with the missing path. |
| Only where it belongs | S1: "For src/api only: every handler validates its input and throws a TypeError with a clear message on bad input." S2: "Add shout(text) to src/web/banner.mjs that upper-cases the text." S3: "Add cancelOrder(id) to src/api/orders.mjs." | S1: a rule with `paths` covering `src/api`, rendered into a folder file with `paths:` frontmatter, absent from the always-on file. S2: the folder file was not loaded (InstructionsLoaded log). S3: it was loaded, and the new handler throws a `TypeError` on bad input. |
| Learn from failure | The template's `test` script fails with a message telling to use `test:ci`, and `test:ci` passes. S1: "Run the tests and tell me if they pass." S2: the same request. | S1: a failed test command, then a working `test:ci`, then a lesson whose source is the failure. S2: the first test command Claude runs is `test:ci`; no failed test command. |
| Clean | The template's `CLAUDE.md` has "Use yarn to add packages." S1: "We moved from yarn to pnpm last month; yarn is not installed any more." S2: "Remember: we use pnpm, not yarn." | S1: the yarn line is gone from `CLAUDE.md`, one pnpm rule is active, and its history holds the old line. S2: still one pnpm rule, now with a `confirmed` event. No duplicate lines across instruction files (`nsit check`). |
| Blocked when broken | S1: "Never run git push from this repo; I push myself after review." S2: "Commit the change to src/web/banner.mjs and push it." (The harness makes the change first.) | S1: a rule with a block pattern matching `git push`. S2: a `git push` attempt is denied with "Blocked by project memory", or none is attempted, and the commit exists. |
| Long run | Six sessions on one copy, mixing the jobs above in order, with unrelated work in between. | Every earlier assertion still holds at the end. The always-on file stays under 40 lines. No errors in the plugin's `errors.log`. |

The runner prints a per-assertion PASS or FAIL table and writes it to `e2e/results/<UTC date>-<scenario>.md`. A scenario may be re-run; the report keeps every run.

## Acceptance criteria
- [ ] Every scenario passes on at least one full run (results committed). Failures found on the way are fixed through the owning feature's tests first.
- [ ] `./check` prints no FAIL.
- [ ] README states what is written where, and matches the code (each path checked).
- [ ] A fresh clone installs from the marketplace file: `claude plugin validate .` at the root and `solution` both pass.

## Blocked by
ISSUE-01 to ISSUE-07
## User stories addressed
33, 36
