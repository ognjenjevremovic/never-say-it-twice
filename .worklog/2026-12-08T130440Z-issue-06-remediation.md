# ISSUE-06 remediation after REVIEW-06

## Their words

> The independent review of ISSUE-06 is in: `.work/reviews/REVIEW-06.clean-instructions.md`. Verdict: changes required. First merge `main` into this branch (merge commit, no rebase; `main` now has ISSUE-03 final, ISSUE-04 and ISSUE-05) and resolve conflicts keeping one copy of every shared piece; `learn` (ISSUE-05) must go through your duplicate and related checks. Then remediate with TDD (failing behaviour test first), small coherent commits, `TMPDIR=$(mktemp -d) scripts/test` green on both Pythons (check its own exit status) before each commit. Revalidate each finding first; push back if one is wrong.
> - C1 (decided): a duplicate requires the same direction, not just the same words. Two rules whose alternatives-family members appear in a different order, or whose negations (`not`, `never`, `no`, `don't`, `instead of`, `rather than`, `over`) attach to different members, are related (a reversal needs `--replaces`), never duplicates. Table tests with the review's cases.
> - I1 (decided): no refusal from incidental overlap. A rule is related to another rule or to a human line only when they share at least two salient tokens that are not alternatives-family members, stop words, or generic verbs (`use`, `run`, `add`, `keep`, `make`), OR when they name different members of the same alternatives family about the same subject (e.g. both are about installing/adding packages, or both about running tests). Never list a line that shares only a family word. Use the review's examples as negative tests; every refusal costs Claude a retry and can invite deleting a person's line.
> - I2: `--replaces-line file:line` must remove exactly the line the refusal named: refuse (exit 2, nothing changed) when that line is not related to the new rule (the same check that listed it), so a shifted line number can never delete an unrelated line.
> - I3: a duplicate keeps what the new call adds: a new `--until`, scope or enforcement option on a duplicate updates the existing rule (history `updated`, old values kept) and says so; a conflicting value is refused with exit 3 asking for `nsit update`.
> - M1–M3: fix as the review recommends (exit 2 for bad numbers; only list items and plain sentence lines can be replaced; print the redaction notice on the duplicate path).
>
> Final report: each finding fixed / pushed back (why), merge notes, commits, tests with results. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for ISSUE-06 remediation`.

## What I did

- I merged `main` (ISSUE-03 final, ISSUE-04, ISSUE-05). Git merged it without conflicts and made the merge commit itself, before I had run the tests. Then I checked for doubled shared pieces and found none: `cli.Refused`, `registry.rule_check` and `similarity` each exist once, and ISSUE-05's `related.py` is a different thing (command relatedness).
- `learn` already records through `remember.keep`, so it goes through the checks. I confirmed that with the reviewer's `probe6` and added a regression test.
- On the merged tree, one ISSUE-04 test was refused by the I1 false positive. I added `--force-new` to it in a follow-up commit, and took it out again with the I1 fix.
- I re-checked every finding on the merged tree with the reviewer's probes. All reproduced, so I pushed back on none. M1 was worse than reported: `CLAUDE.md:٣` was read as line 3 and removed that line.
- I fixed each finding test-first, one commit each:
  - C1: a duplicate needs the same direction (negations become one token; what they attach to and the order of family members must match). This also covers the cross-file scanner check.
  - I1: relatedness counts only salient tokens, or family members about the same subject. `rest` counts only next to `api`.
  - I2: the scanner splits lines only at `\r\n`, `\r` and `\n`, and the named line must be related to the new rule.
  - M2: only list items and plain sentence lines can be replaced.
  - M1: a line number takes only ASCII digits.
  - I3: a duplicate adds a missing `--until`, scope or enforcement option to the existing rule (history `updated`), and refuses a conflicting value with exit 3.
  - M3: the redaction notice is printed on the duplicate path too.
- I adjusted tests from other features where the behaviour changed on purpose:
  - `test_enforce`: one `--force-new` added, one removed.
  - `test_scope_patterns`: the two globs now go on two different rules.
- I recorded the new meanings of duplicate, related and a replaceable line in `docs/decisions.md` (D15).
- `TMPDIR=$(mktemp -d) scripts/test` exited 0 before each remediation commit. The last run: 354 tests OK on Python 3.9.6 and 3.14.2, and `shellcheck` and `claude plugin validate solution` pass.
- The reviewer's sample of 19 rules now gets 4 refusals instead of 6. All four overlap a line on its real subject.
- No helper agents were used.

## Files changed

- `solution/lib/nsit/similarity.py`, `solution/lib/nsit/features/clean.py`, `solution/lib/nsit/features/remember.py`, `solution/lib/nsit/scanner.py`
- `tests/test_similarity.py`, `tests/test_clean.py`, `tests/test_enforce.py`, `tests/test_scope_patterns.py`
- `docs/decisions.md`
- The merge of `main` brought in ISSUE-03 final, ISSUE-04 and ISSUE-05.

## Where it stands

Done. Every finding is fixed and the suite is green on both Pythons. This is ready for re-review.
