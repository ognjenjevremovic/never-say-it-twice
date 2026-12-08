**Their words:**

Implement ISSUE-01 in this worktree (branch `feat/01-foundation`): `.work/issues/ISSUE-01.foundation-and-remember.md`.

Read first, in this order: the issue, `.work/prds/PRD-01 - project-memory-plugin.md` (Modules, CLI contract, Ledger schema, Files written, Hook map), `.work/grills/project-memory-plugin.md` (Q1–Q4, Q12–Q15) and `.work/research/harness-facts.md`. The design decisions there are locked; if you find a contradiction or a gap, choose the option closest to the design record, note it under "Deviations" in your final report, and keep going.

How to work:
- TDD, one vertical slice at a time: one failing behaviour test (through `solution/bin/nsit` or `nsit hook <event>`, against a temporary project), the least code to pass, refactor while green. Suggested slice order: wrapper + runtime check; hook dispatcher fail-safe; command guard approval; ledger + `remember` + redaction; renderer; session state; `list`/`show`/`help`; session-start protocol.
- Build the dispatcher so later features plug in as separate modules that register handlers per event (several issues will be built in parallel on top of this one, so keep shared files small and stable). The CLI likewise registers subcommands.
- Commit each green slice with its tests: `type(scope): Sentence-case description`. Never commit failing tests. Do not push, rebase or squash.
- Before each commit run `scripts/test` (both Pythons) and `shellcheck solution/bin/nsit`; before the last one also `claude plugin validate solution`.
- At the end, check every acceptance criterion in the issue one by one against real command output.

Final report (your last message): acceptance criteria with evidence (command + result), commits, test/lint commands run, deviations, and open risks. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for ISSUE-01 implementation`.

**What I did:**

- I read the issue, PRD, design record and harness facts, then built ISSUE-01 test-first in slices: the `sh` wrapper with the Python 3.9 check; the fail-safe hook dispatcher with a feature registry (features are auto-discovered modules in `nsit/features/`, and CLI subcommands, rule options and rendered-line words register the same way); the command guard; the ledger store with `remember`; redaction; the renderer; session state; `list`/`show`/`help`; and the session-start protocol. I also added the manifest, marketplace owner, MIT `LICENSE`, `hooks.json` with all six events, and `scripts/test`.
- An automated security-review hook from another plugin flagged some code as I committed. I added: `O_NOFOLLOW` on `errors.log`; approved calls run the plugin's own binary by absolute path; no approval when the sandbox is to be disabled; no write whose folder resolves outside the project; and wider URL-credential and quoted-key redaction. I judged its claim that the guard can be bypassed through shell parsing not exploitable and kept the design's rule.
- I checked each acceptance criterion with real commands in scratch projects. I also ran real Claude Code twice in a scratch project with the `./try-plugin` flags: the first session recorded a rule without a permission prompt, and the second answered who, why and when from the loaded rule file.
- No helper agents were used.

**Files changed:**

- `solution/bin/nsit`, `solution/hooks/hooks.json`, `solution/.claude-plugin/plugin.json`, `solution/lib/nsit/` (`__init__`, `main`, `cli`, `dispatch`, `registry`, `paths`, `persist`, `redact`, `ledger`, `render`, `state`, `guard`, `features/{__init__,approval,remember,session,inspect,protocol}.py`)
- `tests/` (`support`, `redaction_data`, `test_runtime`, `test_dispatcher`, `test_guard`, `test_remember`, `test_containment`, `test_redaction`, `test_render`, `test_session_state`, `test_inspect`, `test_session_start`, `test_merge`)
- `scripts/test`, `.claude-plugin/marketplace.json`, `LICENSE`, `.gitignore`

**Where it stands:** done. All acceptance criteria pass, 14 commits sit on `feat/01-foundation`, and nothing is pushed or merged. `./check` still fails, for reasons outside this issue: the README is still the challenge brief, and the issue file holds an example URL with credentials that the secret scan flags.
