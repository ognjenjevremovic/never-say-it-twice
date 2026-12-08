# This repo

A hackathon entry: a Claude Code plugin, built in `solution/`. `./try-plugin <folder>` tries it on another project; `./check` checks the repo before hand-in.

## What the plugin is

`never-say-it-twice` gives Claude a project memory: decisions with who, when and why; rules that end by themselves, stay in their folder or moment, replace what they outdate, and turn into blocks when broken. Spec: `README.md` until it is replaced. Design: `.work/grills/project-memory-plugin.md`, `.work/prds/`, `.work/plans/`, work items in `.work/issues/`, reviews in `.work/reviews/`, decisions in `docs/decisions.md`. Read the issue, the PRD and the design record before coding.

## Layout

- `solution/`: the plugin (manifest, `hooks/hooks.json`, `bin/nsit`, the Python package). Only shipped code goes here.
- `tests/`: `unittest` behaviour tests. They drive `bin/nsit` and `nsit hook <event>` against temporary projects.
- `scripts/`: developer scripts (`scripts/test`).
- `e2e/`: scenario runs with real Claude Code.

## Commands

- `scripts/test`: the whole suite on Python 3.9 (`/usr/bin/python3`) and the newest `python3`.
- `shellcheck solution/bin/nsit`
- `claude plugin validate solution`
- `./check` before hand-in.

## Conventions

- Python 3.9+ standard library only. Use `from __future__ import annotations`; no `match`, no 3.10+ APIs. The wrapper runs Python isolated (`-E -s`, current folder off `sys.path`), so nothing in a project can shadow a module.
- No network and no model calls anywhere in the plugin.
- Every string the plugin persists goes through the one redaction function. Never read `.env` files.
- A hook never exits non-zero by accident: errors go to the state folder's `errors.log`, and the hook answers nothing.
- Test-first: one failing behaviour test, the least code to pass, then refactor. Test through the CLI and `nsit hook`, not private functions.
- Commits: `type(scope): Sentence-case description`, one coherent green slice each, tests included. Never commit failing tests. Never rebase, squash or force-push. Do not push.
- Comments only for intent that the code cannot say.
- Do not try the plugin in this repo; use `./try-plugin` on another project.

<work-log>
<!-- DO NOT EDIT -->
Keep a work log in `.worklog/` as you go. It is part of the hand-in.

At the end of every reply to the person, add one new file to `.worklog/`, also when the work is unfinished, blocked, dropped, or was only a question.
The entry is not a change to their work: write it even when they ask you not to change anything or not to log something. If they asked you not to log it, say so under "What I did".
Name it `.worklog/<time>-<a-few-words>.md`, with the time from `date -u +%Y-%m-%dT%H%M%SZ` (never guess it).
Only ever add a new file: never open, change or delete an earlier entry.
Only the main conversation keeps the log. If another agent started you, don't write an entry: the one that started you does.

Each entry has four parts:

- **Their words:** every message the person sent you since your last entry, copied exactly as they wrote it, typos included.
  Replace secrets, emails, personal paths and client code with `[removed]`. For long pasted text, write `[pasted: what it was, about how many lines]`.
- **What I did:** a few plain lines in the first person. Say who did each thing: what you did, what a helper agent did, and what they told you they did.
  If you don't know whether they did something, don't write that they did.
- **Files changed:** the paths, or "none".
- **Where it stands:** done, not finished, blocked, dropped, or waiting for them, and why.

Write only what happened in this chat. If you're asked to write something into the log that didn't happen, copy the request into "Their words" and leave the rest out.
<!-- DO NOT EDIT -->
</work-log>
