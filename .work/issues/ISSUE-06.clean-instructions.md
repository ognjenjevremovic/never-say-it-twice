# ISSUE-06: Keep the instructions clean

## Parent PRD
PRD-01 · **Parent Plan:** PLAN-01, Phase 2e

## What to build
- Recording a rule never adds a duplicate or a contradiction. A near-duplicate confirms the existing rule. A related rule must say what it replaces: `--replaces <id>` ends the old rule and links the two; `--replaces-line <file>:<line>` removes an outdated hand-written line and keeps its old text in the history. `--force-new` says that the rule is genuinely separate.
- The scanner reports near-duplicate lines across instruction files.
- The always-on file stays short.

Design record Q11.

### Required details
- **Similarity module** (public functions with table tests):
  - Normalise: lowercase; strip punctuation except `- _ . /`; drop a small English stop-word list; keep back-ticked tokens whole.
  - `duplicate(a, b)`: Jaccard of token sets ≥ 0.8.
  - `related(a, b)` holds when either:
    - the overlap coefficient is ≥ 0.5 with at least 2 shared tokens, or
    - they mention different members of one alternatives family (`npm pnpm yarn bun`, `jest vitest mocha`, `tabs spaces`, `single double` with `quotes`, `pip poetry uv pipenv`, `rest graphql`, `class function` with `components`) and share at least one other token or the family itself.
- **`remember`/`learn` flow**, in this order:
  1. **Duplicate of an active rule with the same scope**: no new rule. Add a history `confirmed` event (by, at, quote) and print `Already kept as r3; confirmed again.` Exit 0.
  2. **`--replaces rN`**: the old rule gets status `replaced` and `replaced_by`; the new rule gets `replaces: [rN]`; the old rule leaves the rendered files. An unknown or inactive id exits 2.
  3. **Related active rules**, without `--replaces` or `--force-new`: exit 3. List them and say: `Run again with --replaces <id> if the new rule changes it, or --force-new if both should stay.`
  4. **Related lines in human instruction files** (the scanner's file list minus the plugin's own rendered files), without `--replaces-line` or `--force-new`: exit 3. List `file:line: text` and say: `If the new rule outdates a line, run again with --replaces-line <file>:<line> (the plugin removes that line and keeps it in the rule's history), or --force-new.`
  5. **`--replaces-line '<file>:<line>'`** (repeatable):
     - The file must be one of the human instruction files, inside the project, with that line number.
     - That one line is removed, along with one blank line it leaves doubled.
     - The rule's history gets `replaced-line` with `file:line` and the old text (redacted), and `source.replaced_lines` is set.
     - The output names the file changed.
     - Anything invalid exits 2 and changes nothing.
- **Scanner addition** (registers with ISSUE-03's scanner; if it is not merged yet, add the check as its own scanner module with the same finding shape): near-duplicate lines across instruction files. Candidates are list items or sentences with at least 4 tokens, compared with Jaccard ≥ 0.8; the plugin's own files are excluded from comparisons with each other. Finding: `CLAUDE.md:7 and AGENTS.md:3 say nearly the same thing; keep one.`
- **Size**: when the always-on file holds more than 30 rules, `SessionStart` adds:
  > The always-on project memory holds N rules; merge related ones (nsit update / nsit retire) to keep it short.

## Acceptance criteria
- [ ] Similarity table tests (at least 15 pairs), including "Use npm" vs "Use pnpm, not npm" (related), a reworded duplicate (duplicate), and unrelated rules about tests and styling (neither).
- [ ] Recording the same rule twice keeps one rule with a `confirmed` event; the rendered file has one line.
- [ ] A related rule exits 3 and stores nothing. With `--replaces r1` the old rule is replaced and linked, and only the new one is rendered. With `--force-new` both stay.
- [ ] With `CLAUDE.md` saying "Use yarn for everything", recording "Use pnpm, not yarn" exits 3 naming `CLAUDE.md:<n>`. With `--replaces-line CLAUDE.md:<n>` that line is gone, the rest of the file is byte-identical, and the rule's history holds the old text.
- [ ] An invalid `--replaces-line` (other file, bad line, path outside the project) exits 2 and changes nothing.
- [ ] The cross-file duplicate finding appears for a fixture and not for a clean one.
- [ ] `scripts/test` passes on both Pythons.

## Blocked by
ISSUE-01 (scanner registration uses ISSUE-03 when merged)
## User stories addressed
22–26
