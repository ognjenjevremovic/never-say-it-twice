**Their words:**

> The independent review of ISSUE-07 is in: `.work/reviews/REVIEW-07.capture-gates.md`. Verdict: changes required. First merge `main` into this branch (merge commit, no rebase; `main` now has ISSUE-03 final) and keep the suite green. Then remediate with TDD (failing behaviour test first), small coherent commits, `TMPDIR=$(mktemp -d) scripts/test` green on both Pythons (check its own exit status) before each commit. Revalidate each finding first; push back if one is wrong.
> - I1: a question (ending in `?`, or starting with a question word / auxiliary such as what, why, how, which, should, can, could, would, is, are, do, does) never reads as a decision, including when it contains a dot or a file name; table tests with the review's cases.
> - I2: repeat phrases fire in questions too ("why do you keep using npm?", "how many times…?") — the repeat signal is independent of the question filter.
> - I3: when the failed command is too long to quote safely in a `--failed` argument, the lesson gate suggests `nsit learn '<what works>' --why '<what failed>'` without `--failed` (the lesson then attaches through ISSUE-05's token matching); never print a command that would fail.
> - M1: a decision followed by a tag question ("we use pnpm now, right?") still reads as a decision.
>
> Final report: each finding fixed / pushed back (why), commits, tests with results. After writing your work-log entry, commit it on its own: `chore(worklog): Add entry for ISSUE-07 remediation`.

**What I did:**

- I merged `main` into `feat/07-gates` with a merge commit. `scripts/test` passed on both Pythons (340 tests).
- I re-ran the review's cases against `signals.read` and confirmed I1, I2, M1 and I3.
- I fixed I1, I2 and M1 in `signals.py`, adding the review's cases to the table test plus two hook-level tests:
  - A sentence now ends only at `.`, `!` or `?` followed by whitespace.
  - A sentence starting with a question word or auxiliary counts as a question. "do not" and "don't" are excluded so commands still count.
  - Repeat phrases are matched on the text with questions kept.
  - A `, right?` / `, ok?` / `, didn't we?` tag after a statement leaves the statement standing.
- I pushed back on one case: the review lists "Never edit config.yaml, right?" under I1, but by M1's rule it is a decision with a tag question, so it stays a decision.
- I3 had a wrong premise. With the gate emptying `pending_lessons`, `nsit learn` without `--failed` was saved as a chat lesson, so ISSUE-05's matching could not attach it. A failing test showed this. My fix:
  - The gate offers `--failed` only when the shown text hashes to the stored key and has no control character.
  - It no longer clears `pending_lessons`. Instead it records the keys it asked about in `asked_lessons` and never asks about them again.
- I moved the gate tests' helpers into the base class. Before that, the subclassed test classes re-ran each other's tests.
- I used no helper agents.

**Files changed:**

- `solution/lib/nsit/signals.py`
- `solution/lib/nsit/features/gates.py`
- `tests/test_signals.py`
- `tests/test_gates.py`
- plus the files the merge from `main` brought in

**Where it stands:** Done. `scripts/test` passed (exit 0) on Python 3.9.6 and 3.14.2 (340 tests) before each commit, and shellcheck and `claude plugin validate solution` pass. Nothing pushed.
