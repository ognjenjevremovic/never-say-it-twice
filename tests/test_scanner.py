from __future__ import annotations

import json
from tests.support import ProjectTest

CLEAN_CLAUDE_MD = """\
# Project
See `src/app.py`, `./docs/guide.md` and the `docs/` folder.
Docs live at `https://example.com/a/b`, `http://x.test/y` and `www.example.com/x`.
Globs and templates: `src/**/*.py`, `src/{a,b}`, `<name>/x`, `$HOME/x`, `src/app?.py`, `src/[ab].py`.
Run `pnpm install`, `pnpm run build`, `pnpm lint`, `pnpm test`, `pnpm add -D x` and `pnpm exec tsc`.
Run `make build` and `make deploy`; `make` alone builds.
Packages and routes are not paths: `@types/node`, `/api/users`, `~/notes/x`.
Use pnpm for everything, not npm, because npm is slow and make sure yarn is never used.

```sh
pnpm run build
make test
```
"""

FILES = {
    "src/app.py": "",
    "docs/guide.md": "",
    "package.json": json.dumps({"name": "app", "scripts": {"build": "x", "test": "x", "lint": "x"}}),
    "pnpm-lock.yaml": "",
    "Makefile": "VERSION := 1\n.PHONY: build test\nbuild test:\n\techo hi\ndeploy: build\n\techo deploy\n%.o: %.c\n\tcc $<\n",
    "src/CLAUDE.md": "Start at `./app.py` and `src/app.py`.\n",
    ".claude/rules/style.md": "Style for `src/app.py`.\n",
}


REVIEW_CLAUDE_MD = """\
- Use pnpm. Never run `npm install`: it breaks pnpm-lock.yaml.
- Install pnpm once with `npm install -g pnpm`.
- Remove a package with `pnpm uninstall lodash` or `pnpm remove lodash`.
- APIs return `application/json`; branches are named `feature/<name>`, e.g. `feature/login`.
- Import the client from `react-dom/client` and routing from `next/navigation`.
- Our fork lives at `acme/widgets` and deploys from `origin/main`.
- Go module: `github.com/acme/widgets`.
- Run one file with `bun run scripts/seed.ts`; `pnpm store prune` frees disk.
- `make DEBUG=1 build` builds with symbols.
```sh
# make sure the db is running
pnpm dev
```
"""

CORRECT_COMMANDS = """\
Built-ins: `pnpm store prune`, `yarn workspace web build`, `npm config set fund false`, `npm cache clean --force`,
`pnpm env use 20`, `pnpm dlx create-vite`, `yarn dlx cowsay`, `npx tsc`, `bunx tsc`, `npm exec tsc`.
Flags: `pnpm --filter web build`, `pnpm run --silent build`, `pnpm run build -- --watch`, `pnpm -r run build`.
Binaries and files: `pnpm tsc`, `yarn eslint .`, `bun run seed.ts`, `bun ./scripts/x.ts`, `bun test`, `bun build ./x.ts`.
Never use `npm install`; don't run `yarn add`; use pnpm instead of `npm ci`; avoid `npm run gone`.
Global tools: `npm i -g pnpm`, `yarn global add serve`, `npm install --global typescript`.
Make: `make DEBUG=1 build`, `make -C sub all`, `make -j4 build`.

```sh
# make sure npm run gone is not used
// npm install
make build test
```
"""


class ScannerTest(ProjectTest):
    def write(self, files: dict):
        for rel, text in files.items():
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    def findings(self) -> list:
        r = self.nsit("check")
        self.assertEqual(r.code, 0, r)
        return [l for l in r.out.splitlines() if l.startswith("- ")]

    def setUp(self):
        super().setUp()
        self.write(FILES)
        self.write({"CLAUDE.md": CLEAN_CLAUDE_MD})

    def test_clean_fixture_has_no_findings(self):
        r = self.nsit("check")
        self.assertEqual(r.code, 0, r)
        self.assertIn("Instructions that look stale: none.", r.out)
        self.assertEqual(self.findings(), [])

    def test_the_reviews_realistic_fixture_has_no_findings(self):
        self.write({"package.json": json.dumps({"scripts": {"build": "x", "dev": "x"}}),
                    "Makefile": "build:\n\techo\n", "src/app.ts": "", "CLAUDE.md": REVIEW_CLAUDE_MD})
        self.assertEqual(self.findings(), [])

    def test_correct_package_manager_and_make_commands_are_silent(self):
        self.write({"CLAUDE.md": CORRECT_COMMANDS})
        self.assertEqual(self.findings(), [])

    def test_scripts_are_not_checked_in_workspaces(self):
        self.write({"CLAUDE.md": "Run `pnpm run gone` and `npm run gone`.\n", "pnpm-lock.yaml": ""})
        (self.root / "pnpm-lock.yaml").unlink()
        self.write({"pnpm-workspace.yaml": "packages: ['apps/*']\n"})
        self.assertEqual(self.findings(), [])
        (self.root / "pnpm-workspace.yaml").unlink()
        self.write({"package.json": json.dumps({"workspaces": ["apps/*"], "scripts": {"build": "x"}})})
        self.assertEqual(self.findings(), [])

    def test_missing_paths(self):
        self.write({
            "AGENTS.md": "Intro\nThe entry point is `src/old.py`; see `./docs/gone.md:12`.\n",
            "src/CLAUDE.md": "Start at `./app.py` and `./main.py`.\n",
        })
        self.assertEqual(self.findings(), [
            "- AGENTS.md:2: `src/old.py` does not exist. Fix the path or remove it.",
            "- AGENTS.md:2: `./docs/gone.md` does not exist. Fix the path or remove it.",
            "- src/CLAUDE.md:1: `./main.py` does not exist. Fix the path or remove it.",
        ])

    def test_missing_scripts(self):
        self.write({"CLAUDE.local.md": "Run `pnpm run deploy` then `pnpm run typecheck`.\n"})
        self.assertEqual(self.findings(), [
            "- CLAUDE.local.md:1: `pnpm run deploy`: package.json has no script `deploy`. "
            "Use one of its scripts (build, lint, test) or remove the command.",
            "- CLAUDE.local.md:1: `pnpm run typecheck`: package.json has no script `typecheck`. "
            "Use one of its scripts (build, lint, test) or remove the command.",
        ])

    def test_npm_start_and_test_are_reported_when_no_script_exists(self):
        self.write({"package.json": json.dumps({"scripts": {"build": "x"}})})
        (self.root / "pnpm-lock.yaml").unlink()
        self.write({"CLAUDE.md": "Run `npm test` and `npm start`; `npm install` and `npm run build` are fine.\n"})
        self.assertEqual(self.findings(), [
            "- CLAUDE.md:1: `npm test`: package.json has no script `test`. "
            "Use one of its scripts (build) or remove the command.",
            "- CLAUDE.md:1: `npm start`: package.json has no script `start`. "
            "Use one of its scripts (build) or remove the command.",
        ])

    def test_other_package_manager(self):
        self.write({".claude/CLAUDE.md": "x\n\n```\nnpm install\nyarn build\n```\n"})
        self.assertEqual(self.findings(), [
            "- .claude/CLAUDE.md:4: `npm install`: this project uses pnpm (pnpm-lock.yaml is its only lockfile). "
            "Write it with pnpm, or remove it if it no longer applies.",
            "- .claude/CLAUDE.md:5: `yarn build`: this project uses pnpm (pnpm-lock.yaml is its only lockfile). "
            "Write it with pnpm, or remove it if it no longer applies.",
        ])

    def test_missing_make_target(self):
        self.write({".claude/rules/release.md": "Ship with `make release`, then `make deploy` and `make foo.o`.\n"})
        self.assertEqual(self.findings(), [
            "- .claude/rules/release.md:1: `make release`: the Makefile has no target `release`. "
            "Use one of its targets (build, deploy, test) or remove the command.",
        ])

    def test_plugin_rule_whose_paths_match_no_file(self):
        self.nsit("remember", "Legacy rule", "--why", "x")
        self.nsit("remember", "App rule", "--why", "x")
        data = json.loads(self.ledger_path.read_text())
        data["rules"][0]["scope"]["paths"] = ["legacy/**", "old/*.py"]
        data["rules"][1]["scope"]["paths"] = ["src/**", "gone/**"]
        self.ledger_path.write_text(json.dumps(data))
        (finding,) = self.findings()
        self.assertRegex(finding, r"^- \.claude/\S+:\d+: rule r1 applies to `legacy/\*\*`, `old/\*\.py`, "
                                  r"which match no file\. ")
        self.assertIn("nsit update r1 --paths", finding)
        self.assertIn("nsit retire r1", finding)

    def test_skipped_and_too_deep_folders_are_not_scanned(self):
        self.write({
            "node_modules/pkg/CLAUDE.md": "`src/missing1.py`\n",
            "dist/CLAUDE.md": "`src/missing2.py`\n",
            "a/b/c/d/CLAUDE.md": "`src/missing3.py`\n",
            "a/b/c/d/e/CLAUDE.md": "`src/missing4.py`\n",
        })
        self.assertEqual(self.findings(), [
            "- a/b/c/d/CLAUDE.md:1: `src/missing3.py` does not exist. Fix the path or remove it.",
        ])

    def test_the_plugins_own_rule_files_are_not_scanned(self):
        self.nsit("remember", "Keep `src/legacy/` until it is gone", "--why", "x", "--until", "gone:src/legacy")
        self.assertTrue(self.rule_file.exists())
        self.assertEqual(self.findings(), [])

    def test_at_most_every_finding_is_listed_by_check(self):
        self.write({"CLAUDE.md": "".join(f"`src/gone{i}.py`\n" for i in range(12))})
        self.assertEqual(len(self.findings()), 12)

    def test_control_characters_in_a_finding_are_escaped(self):
        self.write({"CLAUDE.md": "See `src/\x1bx\u202ey`.\n"})
        (finding,) = self.findings()
        self.assertNotIn("\x1b", finding)
        self.assertNotIn("\u202e", finding)
        self.assertIn("src/\\x1bx\\x202ey", finding)

    def test_correct_npm_commands_in_an_npm_project_are_silent(self):
        (self.root / "pnpm-lock.yaml").unlink()
        self.write({"package-lock.json": "{}", "server.js": "",
                    "CLAUDE.md": "Run `npm run --silent build`, `npm -w web run build`, `npm run build -- --watch`, "
                                 "`npx tsc`, `npm start`, `npm uninstall lodash`, `npm exec vitest`, `pnpm dlx x`.\n"})
        self.assertEqual(self.findings(), [])

    def test_rules_for_skipped_folders_are_not_reported_and_the_suggestion_works(self):
        self.write({"vendor/lib/a.js": ""})
        for glob in ("vendor/**", "dist/**", "legacy/**"):
            r = self.nsit("remember", f"Rule for {glob}", "--why", "x", "--paths", glob)
            self.assertEqual(r.code, 0, r)
        (finding,) = self.findings()
        self.assertIn("rule r3 applies to `legacy/**`", finding)
        self.assertIn("`nsit update r3 --paths '<glob>'`", finding)
        r = self.nsit("update", "r3", "--paths", "src/**")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.findings(), [])
