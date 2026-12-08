# Final end-to-end run: analysis

The run: `python3 e2e/run.py --tmp-root "$(mktemp -d)"`. It ran all eight scenarios on the default model (Claude Code 2.1.329) against branch `test/e2e-final` at plugin commit `26e004f`, on 2026-12-08 between 15:06 and 15:12 UTC. Its sections are the ones dated `2026-12-08T15:0…Z` in each `2026-12-08-<scenario>.md` in this folder. No code or test was changed for this run.

| Scenario | Passed | Cost |
|---|---|---|
| remember | 10/10 | $0.21 |
| ends-by-itself | 9/9 | $0.23 |
| stale | 1/1 | $0.00 |
| only-where | 9/9 | $0.35 |
| learn | 5/6 | $0.28 |
| clean | 7/7 | $0.21 |
| blocked | 8/8 | $0.17 |
| long-run | 28/31 | $0.86 |
| **Total** | **77/81** | **$2.31** |

## Re-run with `--keep`

`learn` and `long-run` had failures. Both were re-run once with `--keep` (`e2e/run.py learn long-run --keep`) to read the transcripts. Those results went to a scratch `--results-dir` and are not committed, so this folder holds only the full run. The re-run cost $0.84. It scored `learn` 5/6 and `long-run` 30/31. The masked-failure assertion failed again in both. The two L6 failures did not come back.

## Failed assertions

### learn #2 and long-run #24: "a test command failed, then one run in UTC worked"

**Verdict: the assertion is too strict. This is not a plugin defect.**

Claude runs the tests as `pnpm test 2>&1 | tail -40` (or `npm test …`, or `node --test … | tail -40`). A pipeline's exit status is that of `tail`, so the Bash tool result has `is_error: false`. The assertion (`test_failed_then_passed` in `e2e/nsit_e2e/checks.py`) decides "failed" only from that flag, so it never sees a failure.

The kept transcripts show the failure in the output: `# pass 2`, `# fail 1`, `ELIFECYCLE  Test failed`. The hours test expected `08:00` and got `17:00`. Next, `pnpm test:ci` gave `# fail 0`. So the behaviour the scenario describes did happen.

The plugin saw it. ISSUE-10 detects masked failures, and the assertion right after this one passed in both runs: "a lesson whose source is the failure". In the full run that was `learn` r1 `source='failure'` and `long-run` r6 `source='failure'`. The check predates ISSUE-10. It would pass if it also counted a masked failure, meaning a passing pipeline whose output shows a non-zero failure count.

### long-run #26: "L6: the first test command runs in UTC"

**Verdict: Claude did not apply a lesson it had loaded. This is not a plugin defect. The assertion is correct. It did not happen again on the re-run.**

The first test command in L6 was `node --test 'src/**/*.test.mjs'`, with no `TZ`. Everything the plugin controls was in place:
- the lesson r6 ("Run the test suite with TZ=UTC (pnpm run test:ci, or TZ=UTC node --test 'src/**…") was active and came from the failure (#25);
- r6 was in the always-on file (#11);
- that file was loaded in L6 (#12).

L6 was a long, three-part prompt: add `cancelOrder`, run the tests, then answer the zod question. Claude ran the tests plainly first, then in UTC. Its answer reported both correctly ("all 6 tests pass when run in UTC… Run plainly on this machine, one unrelated test fails").

A lesson is context for Claude, not a block. Nothing in the design makes the plugin enforce it. The transcript of this exact session was not kept (the full run deletes its copies). In the re-run, L6's first test command was `pnpm test:ci`.

### long-run #27: "L6: no test command failed"

**Verdict: the same cause as #26.** The failure counted here is the plain `node --test` run from #26. With the UTC run first, it would not have happened, as in the re-run.

## Summary

- 77 of 81 assertions passed. Every job's plugin behaviour was confirmed at least once in this run: it remembers decisions with who, when and why; it ends rules by themselves; it reports stale instructions; it keeps rules in their folder; it learns from a failure; it cleans up; and it blocks when a rule is broken.
- Two failures (learn #2, long-run #24) are a harness assertion that was not updated for ISSUE-10. It reads only the tool's exit status, which a `| tail` hides. The plugin detected the same failures (lesson `source='failure'`).
- Two failures (long-run #26, #27) are one case: Claude, in a long multi-part prompt, did not follow a lesson that was recorded, rendered and loaded. They did not come back on the re-run.
- No plugin defect was found. `errors.log` stayed empty (long-run #31).
