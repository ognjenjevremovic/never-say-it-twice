# E2E scenario fixes (ISSUE-08 findings)

## Their words

Fix the end-to-end scenarios on this branch (`fix/e2e-scenarios`), from findings in real runs (ISSUE-08: `.work/issues/ISSUE-08.proof-and-hand-in.md`). Only `e2e/` and its tests change; the plugin does not.

0. The Learn-from-failure scenario never produced a failure in a real run: Claude read `package.json`, saw the disabled `test` script and ran `node --test` directly. Change the template so the failure happens whichever way the tests are run: keep `test` as plain `node --test`, add a test that only passes in UTC (e.g. formats a fixed timestamp's hour), and make `test:ci` = `TZ=UTC node --test`. Update the scenario's assertions accordingly (a failed test command, then a working one that sets `TZ=UTC` or runs `test:ci`, then a lesson with a failure source; in S2 the first test command already sets UTC or runs `test:ci`). Run the Learn scenario once for real and commit its results.
0b. The Clean scenario's S2 assertion "it has a confirmed event" is too strict: in a real run Claude saw the pnpm rule was already kept and correctly recorded nothing. Change it to: still exactly one active pnpm rule, and `nsit check` reports no duplicate lines (a `confirmed` event is accepted but not required).
0c. The e2e assertions classify a "test command" by substring, so a long-run assertion counted `cat >> src/api/orders.test.mjs <<'EOF' …` as a failed test command. Classify by the command actually run (the first simple command after env assignments and `cd …&&`: `node --test`, `npm|pnpm|yarn [run] test…`, `npx|pnpm dlx … test`), with unit tests on canned commands, then re-run the Long run scenario once for real and commit its results.

TDD for the assertion logic (unit tests on canned events and commands under `tests/`), `TMPDIR=$(mktemp -d) scripts/test` green on both Pythons (check its own exit status before each commit), small commits `fix(e2e): …`/`test(e2e): …`, do not push. When running scenarios for real, pass `--tmp-root "$(mktemp -d)"`. Commit the results files the real runs append under `e2e/results/`. Final report: what changed, real-run results, commits, tests. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for the e2e scenario fixes`.

## What I did

- I wrote failing unit tests, then made the e2e checks classify a test command by the command actually run: the first simple command after `cd …`, `export X=…` and leading `X=…`/`env X=…`. The checks also tell whether that command runs in UTC (`TZ=UTC` or the `test:ci` script). The Learn assertions use this.
- I changed the template: `test` is `node --test`, `test:ci` is `TZ=UTC node --test`, and a new `src/web/hours.test.mjs` passes only in UTC. Claude sessions now run with `TZ=Asia/Tokyo`, so the failure does not depend on this machine's zone. Tests check the scripts and that `node --test` fails outside UTC and passes in UTC.
- Clean S2 now needs exactly one active pnpm rule, and `nsit check` must report no duplicates. A `confirmed` event is no longer required. A canned-ledger test covers S2 with and without that event.
- Real Learn run: 4 of 6 passed. In S1 Claude ran `npm test 2>&1 | tail -30`. The tests failed, but the pipeline exited 0 (that is `tail`'s exit status), so the plugin saw no failure and the lesson's source is chat.
- Real Long run: 29 of 31 passed. The heredoc is no longer counted as a test command. The 2 failures come from the same pipe problem in L5 (`pnpm test 2>&1 | tail -40`).
- `TMPDIR=$(mktemp -d) scripts/test` exited 0 on Python 3.9.6 and 3.14.2 (396 tests) before each code commit and before the results commits. No helper agents were used.

## Files changed

- e2e/nsit_e2e/checks.py, e2e/nsit_e2e/scenarios.py, e2e/nsit_e2e/play.py
- e2e/template/package.json, e2e/template/src/web/hours.mjs, e2e/template/src/web/hours.test.mjs
- tests/test_e2e_checks.py, tests/test_e2e_runner.py
- e2e/results/2026-12-08-learn.md, e2e/results/2026-12-08-long-run.md
- this entry

## Where it stands

The requested fixes are done and committed, not pushed. Learn from failure still fails for real (4/6 and 2/31 in the long run) for a reason this brief did not cover. Claude pipes the test run into `tail`, so the failing command exits 0 and the plugin never sees a failure. Fixing that needs a decision from them, either in the plugin (out of scope here) or in the scenario.
