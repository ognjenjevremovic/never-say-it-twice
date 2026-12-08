# End-to-end scenarios

Real Claude Code sessions with the plugin, on fresh copies of a small demo project, checked against the files the plugin writes and what Claude did. This is the contract of ISSUE-08 ("Scenarios"): one scenario per job, plus a long run.

**It costs real Claude usage.** That is why it is opt-in and never part of `scripts/test`. A two-session scenario costs roughly $0.15 on the default model; the long run has six sessions. Each claude session is billed to whatever account `claude` is logged in to.

## Run it

```sh
e2e/run.py --dry-run                 # print every scenario's plan; calls nothing, costs nothing
e2e/run.py remember                  # one scenario
e2e/run.py remember only-where       # several
e2e/run.py                           # all of them
e2e/run.py remember --keep           # keep the temporary project copy and the session logs
e2e/run.py remember --model sonnet   # passed to claude --model
```

Other options: `--timeout SECONDS` per claude session (default 900), `--results-dir DIR` (default `e2e/results`), `--tmp-root DIR`: an existing folder the temporary project copy goes in (default: the system temp folder). Needs Python 3.9+, git, node and `claude` on `PATH`.

| Name | Job |
|---|---|
| `remember` | Remember |
| `ends-by-itself` | Ends by itself |
| `stale` | Stale instruction (no claude session: runs `nsit check`) |
| `only-where` | Only where it belongs |
| `learn` | Learn from failure |
| `clean` | Clean |
| `blocked` | Blocked when broken |
| `long-run` | Long run: six sessions on one copy, all checks at the end |

## What a run does

1. Copies `e2e/template/` (a plain-Node ESM shop, nothing to install) to a new temporary folder, runs `git init -b main` and commits it as `E2E Owner`.
2. Plays the scenario's steps in order:
   - **claude sessions**: each one is a separate run in the copy, started the way `./try-plugin` starts Claude:
     `claude -p --output-format stream-json --verbose --setting-sources project,local --plugin-dir <absolute solution> --allowedTools 'Bash(node:*),Bash(npm:*),Bash(pnpm:*),Bash(yarn:*),Bash(npx:*),Bash(git:*),Bash(ls:*),Bash(cat:*),Bash(make:*)' --permission-mode acceptEdits --settings <runner settings>`.
     The scenarios assume the person accepts every change. In `-p` mode, `acceptEdits` alone would deny `node --test` and `git` ("This command requires approval"), so `--allowedTools` allows ordinary development commands only. `nsit` is deliberately not on that list: the plugin must keep approving its own commands, and that is part of what the scenarios test.
     The environment has `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` and `ENABLE_CLAUDEAI_MCP_SERVERS=false`. `CLAUDE_CODE_PLUGIN_DIRS` and the caller's other `CLAUDE*` variables are removed, except where the login lives.
   - **harness steps**: shell commands such as merging a `redesign` branch, or editing a file before a session.
   - **nsit steps**: `nsit check`, with its output kept for the checks.
3. Runs each check right after the step it names, or at the end. A check can read:
   - the ledger;
   - the rendered rule files;
   - the tool calls and tool results parsed from the stream;
   - the final answer;
   - git;
   - the `InstructionsLoaded` log.
4. Prints a PASS/FAIL table and appends it to `e2e/results/<UTC date>-<scenario>.md`. Deletes the copy unless `--keep` is given.

The runner's `--settings` file adds an `InstructionsLoaded` hook (`e2e/log_hook.py`). The hook writes every instruction file Claude Code loads, tagged with the session, to the run's `logs/instructions.jsonl`. It is test-only and never part of the plugin. "Only where it belongs" uses it to prove that a folder rule loads in its folder and nowhere else.

Every claude session also gets a "finished" check, and every harness step a "succeeded" check. A broken run therefore shows up as a failure, not as a pass on missing data.

## Read the results

Each run appends one section to `e2e/results/<UTC date>-<scenario>.md`. Re-runs on the same day go into the same file, newest last. The section header names:

- the pass count;
- the model and Claude Code version;
- the plugin commit;
- each session's time and cost;
- whether the copy was kept.

Each row of the table is one assertion:

| Column | Meaning |
|---|---|
| When | The step it ran after (`S1`, `merge`, …), or `end` |
| Assertion | What must hold, in words |
| Result | `PASS` or `FAIL` |
| Detail | What was actually found, such as the rule id and fields, the answer's start, the commands run, or the files loaded |

The exit code is 0 when everything passed, 1 when any assertion failed, and 2 on a usage error (an unknown scenario name, or `claude` missing).

To dig into a failure, re-run with `--keep`. The kept folder holds:

- `project/`: the copy, with `.claude/never-say-it-twice/` and `.claude/rules/`;
- `logs/S1.stream.jsonl` and `logs/S1.stderr.txt` for each session;
- `logs/instructions.jsonl`;
- `logs/settings.json`.

## Layout

| Path | What |
|---|---|
| `run.py` | The command line |
| `nsit_e2e/scenarios.py` | The scenarios: prompts, harness steps and checks, as data |
| `nsit_e2e/checks.py` | Small assertion functions |
| `nsit_e2e/stream.py` | Turns stream-json into tool calls, results and the answer |
| `nsit_e2e/play.py` | Project setup, the claude command and environment, the step player |
| `nsit_e2e/report.py` | The table and the results file |
| `log_hook.py` | The test-only `InstructionsLoaded` hook |
| `template/` | The demo project |
| `results/` | Committed run reports |

The runner's own logic is covered without calling claude: `tests/test_e2e_*.py`, run by `scripts/test`.

Scenarios that need features not yet merged fail on those assertions until the features land. The scenarios themselves stay unchanged.
