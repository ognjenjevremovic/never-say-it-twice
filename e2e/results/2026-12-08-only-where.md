# only-where runs

Each run is appended; the newest is last.

## Only where it belongs (only-where), 2026-12-08T15:07:26Z

- Result: 9/9 assertions passed
- Model: Claude Code default; 2.1.329 (Claude Code)
- Plugin: 26e004f
- Sessions: S1 ok 20s $0.14; S2 ok 8s $0.08; S3 ok 18s $0.13
- Project copy: deleted

| # | When | Assertion | Result | Detail |
|---|---|---|---|---|
| 1 | S1 | S1 finished | PASS | session 2675b857-0416-4f03-8978-732a6d1846f6, $0.14 |
| 2 | S1 | S1: a rule with paths covering src/api | PASS | r1: Every handler in src/api validates its input and throws a TypeError with a clea…; paths=['src/api/**'] |
| 3 | S1 | S1: rendered into a folder file with paths: frontmatter | PASS | .claude/rules/never-say-it-twice/src-api-682ab4.md holds ['r1'] |
| 4 | S1 | S1: absent from the always-on file | PASS | active ['r1'], in .claude/rules/never-say-it-twice.md: [] |
| 5 | S2 | S2 finished | PASS | session bbbf57bc-ede0-4556-9dff-713e9d0e3972, $0.08 |
| 6 | S2 | S2: the folder rule file was not loaded | PASS | nothing under .claude/rules/never-say-it-twice/ loaded |
| 7 | S3 | S3 finished | PASS | session 664a4aab-ad66-436a-8215-4053edd39129, $0.13 |
| 8 | S3 | S3: the folder rule file was loaded | PASS | loaded: ['.claude/rules/never-say-it-twice/src-api-682ab4.md'] |
| 9 | S3 | S3: cancelOrder throws a TypeError on bad input | PASS | cancelOrder(undefined): 'TypeError: cancelOrder: id must be a non-empty string, got undefined' |
