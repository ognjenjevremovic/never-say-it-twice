**Their words:**

The independent review of ISSUE-01 is in: `.work/reviews/REVIEW-01.foundation-and-remember.md` (commit 44303ab). Verdict: changes required. Remediate on this branch with TDD (a failing behaviour test first for every testable item), in small coherent commits, and keep `scripts/test` green on both Pythons before each commit.

Address all of these; revalidate each against the code first and push back in your report if a finding is wrong:
1. C1: stop redacting serialized JSON (redact values only), and make the secret `key=value` value alternatives unable to start at a quote or whitespace. Regression tests: `--why 'the API needs auth:'`, `--quote 'my password:'`, and a prompt ending in `token=` leave valid JSON in the ledger and session state, and `nsit list` exits 0.
2. I1: redact first, then cap (text, why, quote, and any other capped field). Test a token straddling character 300.
3. I2: bound the secret-key regex (no quadratic rescans) and redact only a bounded window of a prompt before cutting the excerpt. Timing test: 100 KB of `a-a-…` redacts in under 0.5 s.
4. M1: collapse whitespace in `--by` and cap it (80 characters).
5. M2: UTF-8 stdin/stdout/stderr regardless of locale.
6. M5: render under the ledger lock.
7. M6: close the test pipes; replace `tests/test_merge.py`'s private import with behaviour tests through `nsit hook` where possible (keep a registry contract test only if nothing else can reach it, and say why in a one-line comment).
8. M3 (decided): mark "recorded this turn" only for `remember`, `learn`, `update`, `retire`, and only after success: do it in a `PostToolUse` handler that recognises the rewritten approved command (env prefix + absolute binary path), not in the approval.
9. M4 (decided): the entropy rule must not redact ordinary paths: score path segments separately and treat word-like segments (CamelCase, kebab-case, snake_case, file names with extensions) as safe. Keep redacting real high-entropy tokens; a 40-character hex SHA stays redacted (decide nothing else about SHAs).
10. Q2 (decided, changes the issue's contract on purpose): isolate every handler. A handler that raises is logged to `errors.log` with the feature name and skipped; the other handlers' contributions still go out. Test: a raising feature next to the approval feature still yields the approval.
11. Q3 (decided): lock session-state read-modify-write with `fcntl` the way the ledger does.
12. Protocol (from a real smoke run where Claude chained `; ls` onto `nsit remember` and the approval correctly refused it): the session-start protocol must say to run `nsit` as its own command, never chained with `;`, `&&` or pipes, so it runs without a permission prompt. Keep the protocol ≤ 1,500 characters.
13. Speed: start Python once per hook call (fold the version check into the single interpreter run: an old Python must still print the off message / exit as specified; the wrapper must still work if `python3` is Python 2 or missing). Keep shellcheck clean and the runtime tests green.
14. Q1 (decided, keep it): the approval runs the plugin's own binary by absolute path and skips `dangerouslyDisableSandbox` calls. Add one line on each to `docs/decisions.md` under D2.

Final report: each finding with fixed / pushed back (why), commits, tests run with results. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for ISSUE-01 remediation`.

**What I did:**

- I read the review and checked each finding against the code; all fourteen held. I merged `main` into the branch (a merge, not a rebase) to get `docs/decisions.md` for item 14.
- I fixed every item test-first, in 18 commits. Each test failed before its fix, except where noted in the report: the concurrent-writer render race and the parallel session-state race would not reproduce, so I wrote deterministic lock-holding tests that did fail first.
- An automated security-review hook from another plugin flagged several redaction gaps while I worked. I took most of them, each with a test: quoted values with inner quotes, long key names, a private key with no END line, a token cut at the prompt window, and base32 tokens. I pushed back on two: URL credentials longer than 200 characters, and exempting UUIDs (that exemption restores the reviewed behaviour).
- A real Claude Code smoke run in a scratch project confirmed the PostToolUse recording mark works. It also showed that my M4 change redacted UUID session ids; I fixed that with a regression test.
- No helper agents were used.

**Files changed:**

- `solution/bin/nsit`, `solution/lib/nsit/{main,dispatch,persist,redact,ledger,state,guard}.py`, `solution/lib/nsit/features/{approval,remember,session,protocol}.py`
- `tests/{support,test_runtime,test_redaction,test_redaction_safety,test_remember,test_render,test_session_state,test_session_start,test_encoding,test_features}.py`; removed `tests/test_merge.py`
- `docs/decisions.md`

**Where it stands:** done. All 14 review items are fixed, with two partial push-backs on later security-hook suggestions. `scripts/test` passes 91 tests on Python 3.9.6 and 3.14.2, shellcheck is clean, and the plugin validates. `./check` fails only on the README, which ISSUE-08 replaces. Nothing is pushed.
