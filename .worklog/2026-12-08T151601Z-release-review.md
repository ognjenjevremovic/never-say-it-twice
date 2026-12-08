**Their words:**

Release review of `main` before hand-in (branch `review/release`, cut from `main`). You did not write this code; review it cold and read-only (no code changes). The hand-in is scored by running the plugin in Claude Code on an unseen project, through scenarios for six jobs (remember with who/when/why; rules that end and stale instructions; rules only where they belong; learning from failures; clean instructions; blocking a rule that keeps being broken), a long run, and a model reading what the plugin kept (it must say why, where it came from, where it applies). A kept secret scores 0. Organiser must-pass checks: installs and runs from a fresh checkout, plain code, no client code or data.

Read: `README.md`, `docs/decisions.md`, `.work/prds/PRD-01 - project-memory-plugin.md`, `.work/research/harness-facts.md`, the latest results in `e2e/results/`, and all of `solution/`.

Check, with commands you run yourself:
1. Fresh checkout: `git clone` this repo to a temp folder; `claude plugin validate .` and `claude plugin validate solution` there; run `solution/bin/nsit help`; run `TMPDIR=$(mktemp -d) scripts/test` there.
2. `./check` output (no FAIL allowed).
3. Every README claim about behaviour, commands, options and files written matches the code (run the commands it shows against a temp git project).
4. Hook robustness: feed each hook event odd input (empty stdin, invalid JSON, missing fields, huge prompt, non-UTF-8 bytes, paths with spaces, no git, read-only project folder) and confirm exit 0 with valid JSON or nothing, and fast (measure; flag anything over 300 ms typical).
5. Secrets: try to get a secret into any file the plugin writes, through every input channel (prompt, remember/learn text, why, quote, --by, --failed, failing command and error, scope and enforcement patterns, end conditions); confirm `./check`'s secret regex never matches a written file.
6. The command approval cannot be made to approve anything but the plugin's own command.
7. Anything that would make a scorer's run fail: missing runtime handling, a hook that blocks wrongly, a gate that loops, a protocol naming an option that does not exist, Python 3.9 incompatibilities, files written outside the project.

Write `.work/reviews/REVIEW-10.release.md`: verdict; a table of the six jobs plus long run and careful read with evidence; findings (Critical / Important / Minor, each with file:line, reproduction, impact, fix, blocks or not); evidence of every command run; final verdict. Commit only that file: `docs(review): Add the release review`. Then write your work-log entry and commit it on its own: `chore(worklog): Add entry for the release review`.

**What I did:**

- I read the README, the decision log, the harness facts, the e2e results and every file under `solution/`. I only skimmed the PRD. I changed no code.
- I cloned the repo to a temp folder. There I validated the marketplace and the plugin, ran `nsit help`, and ran `scripts/test`: 430 tests passed on Python 3.9.6 and 3.14.2. I also ran `./check`, which was all PASS.
- I wrote my own scripts in a temp folder and used them to try four things on throwaway projects:
  - every hook event with odd input, timing each one;
  - 20 secret shapes through 13 input channels, then a scan of every file the plugin wrote;
  - 41 commands against the self-approval;
  - the README's commands, and six ways of merging a branch for `merged:` rules.
- What I found:
  - No Critical findings.
  - Four Important ones:
    - A password said in plain words is kept, including as the default quote. This one should be fixed before hand-in.
    - The Stop gate fires on about 40% of ordinary prompts.
    - `merged:` never ends after a fast-forward merge when the rule was recorded at the branch tip.
    - The recorded e2e runs are older than the current code.
  - Seven Minor ones.
- I wrote `.work/reviews/REVIEW-10.release.md` and committed it alone as `docs(review): Add the release review` (6f0d04f).
- No helper agents were used.

**Files changed:**

- `.work/reviews/REVIEW-10.release.md`
- `.worklog/2026-12-08T151601Z-release-review.md`

**Where it stands:** Done. The verdict is "ship after fixing I1". The fixes and an e2e re-run are left to them.
