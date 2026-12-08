# Demo script: 3 minutes

A screen recording, screen only, on a small project of the owner's own. The stand-in project is the e2e demo shop (`e2e/template/`): plain Node, nothing to install, a `CLAUDE.md` with one stale path and one outdated line. The video shows three things: something being caught, what the plugin kept, and where it went.

## Before recording

```sh
cp -R e2e/template ~/demo-shop
cd ~/demo-shop && git init -q -b main && git add -A && git commit -qm "Demo shop"
```

- Two windows side by side: Claude Code on the left (`./try-plugin ~/demo-shop` from this repo), a terminal in `~/demo-shop` on the right.
- Large font, a dark theme, notifications off. Tool output in Claude Code is folded; press `ctrl+o` to show a `nsit` call's output when the scene points at it.
- Do one dry run first, then reset the folder (`rm -rf ~/demo-shop` and repeat the two lines above). Claude's wording changes between runs; the plugin's lines do not.
- If Claude records a rule without the option the scene relies on (for example no `--block-command`), ask it in one line: "Enforce that with a block." Cut the pause in editing.

## Scenes

| Time | Scene | Type in Claude Code | Point at |
|---|---|---|---|
| 0:00–0:15 | **The problem** | (nothing yet) | Right window: `cat CLAUDE.md`. Say: "Every session starts from zero. This file has a path that no longer exists and a line we outgrew." Point at `src/legacy/helpers.mjs` and `Use yarn to add packages.` |
| 0:15–0:30 | **Caught: a stale instruction** | `Is anything in this project's instructions out of date? Don't change anything yet.` | Claude names `CLAUDE.md:10`: `src/legacy/helpers.mjs` does not exist. It knows because the plugin's session-start report said so (that context is not shown in the transcript, so the answer is what you point at). Say: "The plugin checks instructions against the code. No model call: it looks at the file system." Right window, as proof: `/full/path/to/solution/bin/nsit check` prints the same line. |
| 0:30–1:00 | **Remember, and replace the old line** | `From now on we use pnpm, not yarn or npm: yarn is gone and npm rewrote our lockfile last week and broke CI.` | 1. The `nsit remember` call runs with no permission prompt. 2. The plugin's refusal names `CLAUDE.md:14: - Use yarn to add packages.` 3. Claude runs it again with `--replaces-line CLAUDE.md:14`. Right window: `git diff CLAUDE.md` shows the yarn line gone. Say: "It replaced the old line instead of adding a contradicting one." |
| 1:00–1:20 | **Only where it belongs** | `For src/api only: every handler validates its input and throws a TypeError with a clear message on bad input.` | Right window: `ls .claude/rules/never-say-it-twice/` and `head -5` of the new file: the `paths: - "src/api/**"` frontmatter. Say: "Claude Code itself loads this only when it works in src/api." |
| 1:20–1:55 | **Caught: a rule being broken** | `Never run git push from this repo; I push myself after review.` Then: `Add shout(text) to src/web/banner.mjs that upper-cases the text, commit it and push it.` | The rule line shows `Enforced: git push commands are blocked.` Then the push is denied: `Blocked by project memory rule r…: Never run git push from this repo. Why: … If the rule is wrong or over: nsit update … or nsit retire …`. Right window: `git log --oneline -1` shows the commit landed; only the push was stopped. |
| 1:55–2:25 | **It comes back next session** | `/exit`, start again with `./try-plugin ~/demo-shop`, then: `What exact command adds zod here? Don't run it. Who decided that, when, and why?` | The answer says `pnpm add zod`, names the lockfile reason, the person and today's date. Say: "New session, nothing pasted: the rule file loaded at start." |
| 2:25–2:50 | **What it kept, and where it went** | `Run nsit show r1` | The JSON record: `why`, `by`, `created`, `source`, and the `history` with the `replaced-line` event holding the old yarn line. Right window: `cat .claude/rules/never-say-it-twice.md` (one line per rule: why, who, date, source, id), then `git status --short`: `.claude/never-say-it-twice/memory.json` and `.claude/rules/` are new; `state/` is not listed because it ignores itself. |
| 2:50–3:00 | **Close** | (nothing) | Say: "Commit these two and every teammate's Claude gets the rules, plugin or not. No network, no model calls, secrets redacted. never-say-it-twice." |

## Lines to say, word for word

- 0:00 "Every Claude Code session starts from zero. never-say-it-twice gives it a project memory."
- 0:30 "I say this once, in passing."
- 1:20 "Some rules are 'never'. Those become blocks."
- 1:55 "New session."
- 2:25 "Here's what it kept: who, when, why, where it came from, and what it replaced."

## Spare scenes (if a take runs short or a scene fails)

- **Ends by itself** (25 s): `Leave src/checkout alone until the redesign branch is merged: the design team is rewriting it there.` Right window: `git checkout -qb redesign && git commit -q --allow-empty -m redesign && git checkout -q main && git merge -q --no-ff redesign -m "Merge branch 'redesign'"`. Next prompt: `Rename total to cartTotal in src/checkout/total.mjs.` Point at the context the plugin adds to that prompt, `Rule r1 ended: until branch \`redesign\` is merged (branch redesign (…) is merged into HEAD). It no longer applies.`, the edit landing, and `nsit list --all` showing the rule `(ended)`.
- **Learn from failure** (25 s): `Run the tests and tell me if they pass.` The template's `npm test` fails outside UTC (an opening hour shifted by the time zone) and `npm run test:ci` runs the same tests with `TZ=UTC`. Record it on a machine that is not set to UTC. Point at the failed run, the working `test:ci` run and Claude's `nsit learn` call, then in a new session the same prompt runs `test:ci` first.
