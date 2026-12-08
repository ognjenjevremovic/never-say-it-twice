# ISSUE-07: Make sure Claude records

## Parent PRD
PRD-01 · **Parent Plan:** PLAN-01, Phase 3

## What to build
Two of the three capture layers. (The protocol at session start is ISSUE-01.)
- **Prompt signals:** a message that reads like a decision or correction adds a one-line nudge next to the prompt. A repeated correction adds a nudge toward a block.
- **Stop gate:** once per turn, before Claude stops, if a strong signal fired or a fail-then-fix pair is pending and nothing was recorded that turn, Claude is asked to record or to say in one line why there is nothing to keep.

Design record Q9.

### Required details
- **Signals module** (public function, table tests): returns `{decision: bool, repeat: bool}` for a prompt.
  - **Strong decision phrases** (case-insensitive, word boundaries):
    - `from now on`, `going forward`, `from here on`
    - `always`, `never`, `don't ever`, `do not ever`
    - `we decided`, `we agreed`, `let's agree`, `we use`, `we don't use`
    - `remember that|to`
    - `instead of`, `rather than`
    - `stop using|doing|running`, `no more`
    - `until`, `for now`
    - `leave … alone`
    - `make sure to|you always`
    - `the rule is`
    - `prefer … over`
  - **Repeat phrases:** `I told you`, `again`, `how many times`, `keep forgetting|doing|using|running`, `still using|doing|running`, `as I said`.
  - Ignore text inside back-ticks and code fences, and prompts that start with `/`.
- **`UserPromptSubmit`**:
  - On `decision`: `additionalContext`:
    > The person's message reads like a decision, preference or correction. If it is one, record it now with nsit remember (why: their reason, or 'reason not given'; add --until, --paths, --when-command or --block-* if they said when, where or never).
  - On `repeat`, additionally:
    > They are repeating a correction, so the rule was broken before: record it with --block-command or --block-paths (or --replaces the rule it repeats) so the action is blocked next time.
  - Store the flags and the excerpt in the turn's state.
- **Turn bookkeeping**: the `nsit` approval (ISSUE-01) marks `recorded_this_turn` for `remember`, `learn`, `update` and `retire` (not `list`, `show`, `check` or `help`). The marker resets at each `UserPromptSubmit`.
- **`Stop`**: when `stop_hook_active` is false, collect reasons:
  1. The turn had `decision` and nothing was recorded:
     > This turn's message looked like a decision or correction ("<excerpt, at most 120 characters>") and nothing was recorded. Record it with nsit remember, or say in one line why there is nothing to keep.
  2. `pending_lessons` is non-empty and no `learn` ran this turn:
     > `<failed>` failed (<signature>) and `<fixed>` then worked. If that is how this project works, record it with nsit learn; if it was a one-off, say so in one line.

  If there are reasons, answer `decision: block` with the reasons joined, then clear the turn's flags and pending lessons, so the next turn is never gated for the same thing. When `stop_hook_active` is true, answer nothing.

## Acceptance criteria
- [ ] Signals table tests (at least 20 prompts), including negatives: questions, code in back-ticks containing "never", slash commands, and "always" inside a quoted error message in back-ticks.
- [ ] Decision prompt: the nudge is present. Plain prompt: nothing.
- [ ] Repeat prompt: both lines present.
- [ ] Stop after a decision prompt with no recording blocks once with the excerpt. Stop with `stop_hook_active: true` answers nothing. Stop after `nsit remember` was approved in the turn answers nothing.
- [ ] Stop with a pending lesson and no `learn` blocks with the pair; after `nsit learn` it does not.
- [ ] `scripts/test` passes on both Pythons.

## Blocked by
ISSUE-01, ISSUE-05 (pending lessons)
## User stories addressed
7, 19
