# REVIEW-07: Capture gates (ISSUE-07)

- **Branch:** `feat/07-gates`, range `0ea64a5..HEAD` (4 feature commits and 1 work-log commit)
- **Files reviewed:** `solution/lib/nsit/signals.py` (new), `solution/lib/nsit/features/gates.py` (new), `tests/test_signals.py`, `tests/test_gates.py`, `tests/test_session_state.py` (one assertion loosened). I also read the code they depend on: `features/session.py`, `features/failures.py`, `state.py`, `guard.py`, `dispatch.py`, `registry.py`, `ledger.cap`.
- **Sources:** ISSUE-07, PRD-01 (stories 7 and 19, module and hook tables), design record Q9 and the risk note on Stop false positives, harness facts S5 and S6.
- **Reviewed cold.** I changed no code or tests.

## Production-readiness verdict

**Not ready to merge yet. Two small fixes are needed in `signals.py`.** The Stop gate is well built. It fires at most once per turn: it checks `stop_hook_active`, and it also clears the signal and the pending lessons, so even without that flag it would not loop. It works correctly with the recorded-this-turn marker (a turn-number comparison) and with ISSUE-05's pending lessons. The question filter in `signals.py` is the problem, and it fails both ways:

- It splits sentences on every `.`. So a question that names a file or a version (`setup.py?`, `v1.2?`) counts as a statement. Claude gets a nudge and then **a whole extra turn at Stop** (I1).
- It drops questions for repeat phrases too. So the issue's own repeat phrases (`how many times …?`, `why are you still using …?`) never fire, and the nudge toward a block is lost exactly when the person is most annoyed (I2).

There is also one non-blocking defect: for commands over 200 characters, the lesson gate tells Claude to run an `nsit learn --failed …` command that fails (I3).

## Acceptance-criterion matrix

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Signals table tests, ≥ 20 prompts, with negatives: questions, code in back-ticks containing "never", slash commands, "always" inside a back-ticked error | **Satisfied** (tests); **partial** (behaviour) | `tests/test_signals.py:13-64`: 48 rows covering every listed negative. But questions are recognised only when they contain no `.` before the `?` (I1), and question-shaped repeats are lost (I2). |
| 2 | Decision prompt: nudge present. Plain prompt: nothing | **Satisfied** | `gates.py:30-46`; `tests/test_gates.py` `test_a_decision_prompt_gets_the_nudge`, `test_a_plain_prompt_gets_nothing`. The nudge text matches the issue word for word. |
| 3 | Repeat prompt: both lines present | **Satisfied** | `gates.py:43-44`; `test_a_repeat_prompt_gets_both_lines`. A repeat-only prompt also gets both lines, which matches "Repeat prompt: both lines present". |
| 4a | Stop after an unrecorded decision blocks once, with the excerpt | **Satisfied** | `gates.py:49-56, 79-91`; `test_stop_after_an_unrecorded_decision_blocks_once_with_the_excerpt`. The excerpt is redacted and ≤ 120 characters (`test_the_turn_keeps_the_flags_and_a_redacted_excerpt`). |
| 4b | Stop with `stop_hook_active: true` answers nothing | **Satisfied** | `gates.py:81`; `test_stop_while_a_stop_hook_is_active_answers_nothing`. |
| 4c | Stop after an approved `nsit remember` in the turn answers nothing | **Satisfied** | `recorded_turn == turn` (`gates.py:52`, set by `session.note_recording` at PostToolUse); `test_stop_after_a_recording_in_the_turn_answers_nothing`, `test_a_recording_in_an_earlier_turn_does_not_count`. |
| 5 | Stop with a pending lesson and no `learn` blocks with the pair; after `nsit learn` it does not | **Satisfied** (I3 for commands over 200 characters) | `gates.py:59-76`; `LessonStopTest` (6 tests, including "another recording does not silence it" and "a learn in an earlier turn does not count"). |
| 6 | `scripts/test` passes on both Pythons | **Satisfied** | 277 tests OK on 3.9.6 and on 3.14.2 (below). |
| Detail | Clear the turn's flags and pending lessons after blocking, so the next turn is never gated for the same thing | **Satisfied** | `gates.py:89-90`; the follow-up `prompt("Thanks")` and `stop()` in `test_stop_with_a_pending_lesson_blocks_once_with_the_pair`. |
| Detail | The marker covers `remember`, `learn`, `update`, `retire`, not read-only subcommands | **Satisfied** | `guard.RECORDING`; reused, not changed here. |

## Findings

### Confirmed defects

#### I1 (Important, blocks approval). A question with a dot in it reads as a decision, which costs a nudge and a whole extra turn at Stop

- **Where:** `solution/lib/nsit/signals.py:36` (`_SENTENCE = r"[^.!?\n]+[.!?]*"`) and `:43`.
- **Requirement broken:** ISSUE-07 acceptance criterion 1 ("negatives: questions"). Design record risk note: "The Stop gate can fire on a false positive … It is limited to strong signals." The focus of this review is decision false positives at Stop.
- **Scenario (reproduced):**
  ```
  signals.read("Should we always pin v1.2?")          -> decision True
  signals.read("Never edit config.yaml, right?")      -> decision True
  hook user-prompt-submit {"prompt":"Do we always need to rebuild after editing setup.py?"}
     -> decision nudge
  hook stop {"stop_hook_active":false}
     -> {"decision":"block","reason":"This turn's message looked like a decision ... (\"Do we always need to rebuild after editing setup.py?\") ..."}
  ```
  The sentence pattern splits at every `.`, so `"Do we always need to rebuild after editing setup."` becomes its own "sentence" with no `?`, and `always` matches. Developers often ask questions that name files (`*.py`, `package.json`), versions or URLs.
- **Impact:** an extra nudge, plus an extra Claude turn at Stop on a plain question. The design accepted that cost only for real statements.
- **Fix:** end a sentence only at `.`, `!` or `?` followed by whitespace or the end of the text (for example, find sentences with `[^\n]+?(?:[.!?]+(?=\s|$)|$)`), and add table rows `Do we always rebuild after editing setup.py?` and `Should we always pin v1.2?` as negatives.

#### I2 (Important, blocks approval). Repeat phrases asked as a question never fire, so the nudge toward a block is lost

- **Where:** `solution/lib/nsit/signals.py:43, 51`. `_REPEAT` searches the text after question sentences have been removed.
- **Requirement broken:** ISSUE-07 Required details, repeat phrases `how many times`, `still using|doing|running`, `I told you`; "A repeated correction adds a nudge toward a block". PRD story 28.
- **Scenario (reproduced):**
  ```
  signals.read("How many times do I have to tell you?")  -> {decision: False, repeat: False}
  signals.read("Why are you still using npm?")           -> {decision: False, repeat: False}
  signals.read("I told you, didn't I?")                  -> {decision: False, repeat: False}
  ```
  `how many times` is almost always a question, so as built it rarely fires. The table row `How many times do I have to say it` passes only because it has no `?`.
- **Impact:** an exasperated correction, the strongest sign that a rule was broken before, gets no repeat nudge, and Claude is not steered to `--block-*`. The issue lists questions as negatives only for decisions; repeat phrases carry no such exception.
- **Fix:** test `_REPEAT` against the text with code removed but questions kept. Add the three prompts above to the table as `R`.

#### I3 (Important, does not block). For a failed command over 200 characters, the lesson gate gives Claude an `nsit learn --failed …` command that fails

- **Where:** `solution/lib/nsit/features/gates.py:76` passes the stored `failed` text, which is capped at 200 characters with `…` (`failures.clip`). `failures._named_failure` (`failures.py:245-258`) matches by `command_key` of the full command.
- **Requirement broken:** ISSUE-07 Stop reason 2 ("record it with nsit learn"); PRD story 19 (lessons are not lost). The gate's own comment says `--failed` "keeps the lesson tied to its failure after the gate empties the pending lessons".
- **Scenario (reproduced with `/tmp` probe, project path containing a space):** a 340-character `npm test -- --reporter=verbose src/module_00.test.js …` fails, then the `pnpm …` version works. Stop blocks with `--failed 'npm test -- … src/module_07.…'`. Running that exact suggested command gives exit 2: `nsit learn: --failed '…' matches no failed command kept here`. The gate has already emptied `pending_lessons` and `pair_fix` already removed the failure from `pending_failures`. So if Claude retries without `--failed`, the lesson is saved with `source.type: "chat"` and loses its failure link, and ISSUE-05's recurrence deny never fires for it.
- **Impact:** an extra failed tool call, and a lesson that is not linked to its failure, for long commands only (pipelines and long test invocations are common). ISSUE-05's session-start notice (`failures.py:207`) has the same pattern. That part is pre-existing, but this branch adds a second, more frequent path that clears state first.
- **Fix:** let `_named_failure` also accept a candidate whose stored `command` equals `clip(failed, COMMAND_LIMIT)`, or the capped text itself when it ends in `…`. Or have the gate keep the pair's `key` in state until the next prompt. Add a test with a command over 200 characters.

#### M1 (Minor, does not block). A decision followed by a tag question is lost

- **Where:** `signals.py:43`.
- **Scenario:** `signals.read("From now on use pnpm, ok?")` gives `decision False`. The whole sentence ends in `?`, so it is dropped.
- **Impact:** a false negative (no nudge, no gate). It is the cheaper direction, and it is rarer than I1.
- **Fix (optional, alongside I1):** treat as a question only a sentence that both ends in `?` and does not start with a strong statement phrase, or accept this gap knowingly.

### Questions and unresolved decisions (not defects)

1. **Descriptive uses of locked phrases fire the Stop gate.** `The test never finishes`, `This function always returns null`, `Wait until the build finishes`, `Fix it for now`, `Rather than guess, read the logs`, `I prefer to go over the diff first`, `no more than 3 retries in the loop` all read as decisions, and each costs an extra turn at Stop. These phrases are in the locked list (ISSUE-07, Q9), so this is not a defect of this branch. But it is the main cost of the gate. I recommend the design owner decide whether the bare words `always`, `never`, `until` and `for now` should still arm the Stop gate, or only add the nudge (a weak/strong split; PRD "Signals" already mentions "weak and strong").
2. **`again` alone is a repeat.** `Run the tests again` and `It fails again` get the "they are repeating a correction … --block-command" line. That costs only a nudge (repeat does not arm the gate), but the advice is wrong in that context. The phrase is in the locked list, so the same decision applies.
3. **`tests/test_session_state.py:19` now checks only the exit code**, because its prompt (`From now on use pnpm. …`) now produces a nudge. That is correct, though changing the prompt would have kept the "this feature answers nothing" check. Not blocking.

### Checked and found sound

- **No loop:** `stop_hook_active` is checked (S6). After a block the signal is removed and `pending_lessons` are cleared, so a later Stop without the flag also answers nothing (probe: a second `stop {}` gives empty output).
- **Turn marker:** the gate compares `signal.turn` and `recorded_turn`/`learned_turn` with the current `turn`, which `session.record_prompt` increments at order 0, before `read_prompt` at order 60. A recording in an earlier turn does not count (tested). Lessons that arise during the continuation turn (Stop with `stop_hook_active`) carry over to the next turn's Stop. That is acceptable: no `learn` ran in that next turn either.
- **ISSUE-05 interplay:** a successful `nsit learn` already empties `pending_lessons` itself. `learned_turn` additionally silences pairs formed later in the same turn, as the issue specifies ("no learn ran this turn"). A non-learn recording does not silence the lesson gate (tested).
- **Secrets:** the excerpt goes through `state.excerpt` (redaction) before `ledger.cap`. The pair text was redacted when it was stored by ISSUE-05. The test checks that the secret is absent from the whole session file.
- **Hooks never fail:** odd input (`prompt: null`, a list, `stop_hook_active: "false"`, `[]`, invalid JSON) always exits 0 with empty or valid JSON output. Unreadable events are logged to `errors.log`.
- **Command approval:** unchanged by this branch. `note_learn` only reads `guard.recorded_subcommand`, which accepts only commands the guard rewrote.
- **Python 3.9:** `from __future__ import annotations`, no `match`, no 3.10+ APIs. `{"turn": …, **found, …}` is valid on 3.9. The suite passes on 3.9.6.
- **Tests:** they test behaviour, through `nsit hook` and the CLI. `signals.read` is tested directly, as PRD "Testing" allows for pure-logic modules.

## Test, lint and manual evidence

| Command | Result |
|---|---|
| `TMPDIR=$(mktemp -d) scripts/test` | Python 3.9.6: `Ran 277 tests … OK`; Python 3.14.2: `Ran 277 tests … OK` |
| `shellcheck solution/bin/nsit` | clean |
| `claude plugin validate solution` | `✔ Validation passed` |
| `git diff --check 0ea64a5..HEAD` | clean |
| `signals.read` probe, 25 prompts (`/usr/bin/python3 -I`) | I1, I2, M1 and question 1 reproduced as quoted above |
| Hook probe in a temporary git project at `…/my proj` (`nsit hook user-prompt-submit` / `post-tool-use-failure` / `post-tool-use` / `stop`, then `nsit learn --failed`) | I1 Stop block reproduced; I3 `learn` exit 2 reproduced; no-loop and odd-input checks pass |

## Documentation conflicts

- None between the branch and the issue text. Question 1 is a tension between the locked phrase list and the design record's "limited to strong signals"; it is for the design owner, not this branch.

## Recommended remediation order

1. **I1 + I2 together** in `signals.py`: split sentences only at a terminator followed by whitespace or end, and match repeats on the text with questions kept. Add about five table rows. This is one small commit.
2. **I3:** make `--failed` accept the capped display text, or keep the key. Add a test with a command over 200 characters. This also fixes the ISSUE-05 notice path.
3. M1 and questions 1 and 2: design owner decision, optional.

## Final verdict

**Changes required.** I1 and I2 are both small, local fixes in `signals.py`. After them, and with I3 tracked, the branch can merge with non-blocking notes.
