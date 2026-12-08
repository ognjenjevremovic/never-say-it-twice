"""Keep the instructions clean: a new rule never duplicates or contradicts what is already kept.

A near-duplicate of an active rule with the same scope confirms that rule instead of adding one. A rule
related to an active one is refused until it says `--replaces <id>` (the old rule ends, linked both ways)
or `--force-new`; one related to a line of a human instruction file (the scanner's file list, which leaves
out the plugin's own files) is refused until it says `--replaces-line <file>:<line>` or `--force-new`.
The scanner reports near-duplicate lines across instruction files, and session start asks for a merge
when the always-on file grows past ALWAYS_ON_CAP rules.
"""
from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path

from .. import cli, ledger, persist, render, scanner, similarity
from ..redact import redact
from ..registry import on, rule_check, rule_words

RELATED_RULES = "Refused: the new rule touches what these active rules say:"
RULES_ADVICE = "Run again with --replaces <id> if the new rule changes it, or --force-new if both should stay."
RELATED_LINES = "Refused: the new rule touches these lines in the instruction files:"
LINES_ADVICE = ("If the new rule outdates a line, run again with --replaces-line <file>:<line> (the plugin removes "
                "that line and keeps it in the rule's history), or --force-new.")
SHOWN_LIMIT = 160
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_LIST_MARKER = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def statements(f) -> list:
    """`(line number, line, [sentences])` of each instruction line of a file: a list item or a plain sentence
    line, not blank, a heading, a comment, a table row, front matter or fenced code. A list item's marker is
    left out of its sentences. Only these lines are listed as related, and only these can be replaced."""
    out, front = [], bool(f.lines) and f.lines[0].strip() == "---"
    for number, line, fenced in f._walk():
        if front:
            front = not (number > 1 and line.strip() == "---")
            continue
        text = line.strip()
        if fenced or not text or text.startswith(("#", "<!--", "|")):
            continue
        body = _LIST_MARKER.sub("", text)
        out.append((number, line, [s for s in _SENTENCE_END.split(body) if s.strip()]))
    return out


def shown(text: str) -> str:
    """A file's line as the output quotes it: one line, redacted, escaped and short."""
    text = scanner._printable(redact(" ".join(text.split())))
    return text if len(text) <= SHOWN_LIMIT else text[: SHOWN_LIMIT - 1] + "…"


def related_lines(project, text: str) -> list:
    """`file:line: text` of every human instruction line related to the text."""
    found = []
    for f in scanner.instruction_files(project):
        for number, line, sentences in statements(f):
            if any(similarity.related(s, text) for s in sentences):
                found.append(f"{scanner._printable(f.rel)}:{number}: {shown(line)}")
    return found


def _scope_key(rule: dict) -> tuple:
    scope = rule.get("scope") or {}
    return tuple(tuple(sorted(str(v) for v in scope.get(k) or [])) for k in ("paths", "commands", "prompts"))


def _confirm(existing: dict, rule: dict) -> None:
    quote = (rule.get("source") or {}).get("quote")
    detail = f"confirmed by {rule.get('by')}" + (f': "{quote}"' if quote else "")
    if rule.get("why") and rule.get("why") != existing.get("why"):
        detail += f'; why: "{rule["why"]}"'
    ledger.history(existing, "confirmed", redact(detail))


# What a duplicate can add to the rule it confirms: (section, key, how it is shown).
ADDABLE = (("until", None, "--until"), ("scope", "paths", "--paths"), ("scope", "commands", "--when-command"),
           ("scope", "prompts", "--when-prompt"), ("enforce", "block_commands", "--block-command"),
           ("enforce", "block_paths", "--block-paths"), ("enforce", "detect_commands", "--detect-command"))


def _value(rule: dict, section: str, key):
    value = rule.get(section)
    if key is not None:
        value = (value or {}).get(key)
    return value or None


def _same_value(a, b) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):  # an end condition: its kind and value, not its baseline
        return (a.get("kind"), a.get("value")) == (b.get("kind"), b.get("value"))
    return a == b


def _shown_value(value) -> str:
    if isinstance(value, dict):
        return str(value.get("text") or value.get("value"))
    return ", ".join(str(v) for v in value) if isinstance(value, list) else str(value)


def _add_to(existing: dict, rule: dict) -> list:
    """Give the confirmed rule what the new call adds (an end condition, scope, enforcement it lacks); returns
    the sections changed. A value that differs from one the rule already has is refused."""
    changed = copy.deepcopy(existing)
    conflicts = []
    for section, key, flag in ADDABLE:
        new, old = _value(rule, section, key), _value(existing, section, key)
        if new is None or _same_value(new, old):
            continue
        if old is not None:
            conflicts.append(f"{flag} {_shown_value(old)} (this call gives {_shown_value(new)})")
        elif key is None:
            changed[section] = copy.deepcopy(new)
        else:
            changed.setdefault(section, {})[key] = copy.deepcopy(new)
    if conflicts:
        raise cli.Refused(
            f"Already kept as {existing['id']}, which says " + "; ".join(conflicts) + ". Change it with "
            f"nsit update {existing['id']} (the history keeps the old value), or run again with "
            f"--replaces {existing['id']} to replace it.")
    if (rule.get("enforce") or {}).get("mode") == "block" and "enforce" in changed:
        changed["enforce"]["mode"] = "block"
    sections = [s for s in ("until", "scope", "enforce") if changed.get(s) != existing.get(s)]
    if sections:
        ledger.history(existing, "updated", "; ".join(
            f"{s} was {json.dumps(existing.get(s), ensure_ascii=False)}" for s in sections))
        for section in sections:
            existing[section] = changed[section]
    return sections


def _to_replace(data: dict, new: dict, args) -> list:
    """The active rules `--replaces` names; an unknown or inactive id is a usage error."""
    found = []
    for rule_id in getattr(args, "replaces", None) or []:
        rule = ledger.find(data, rule_id)
        if rule is None or rule is new:
            raise cli.UsageError(f"nsit {args.command}: no rule {rule_id} to replace (see `nsit list --all`)")
        if rule.get("status") != "active":
            raise cli.UsageError(f"nsit {args.command}: {rule_id} is {rule.get('status')}; "
                                 "only an active rule can be replaced")
        if rule not in found:
            found.append(rule)
    return found


def _replace(old: dict, new: dict) -> str:
    old["status"] = "replaced"
    old["replaced_by"] = new["id"]
    ledger.history(old, "replaced", f"replaced by {new['id']}")
    new["replaces"] = sorted(set(new.get("replaces") or []) | {old["id"]}, key=lambda i: (len(i), i))
    ledger.history(new, "replaces", f"replaces {old['id']}")
    return f"{old['id']} is replaced by {new['id']}; it leaves the rule files and keeps its history."


OLD_TEXT_LIMIT = 1000


class LineTarget:
    """One `--replaces-line`: a line of a human instruction file, as bytes, so the rest stays byte-identical."""

    def __init__(self, rel: str, path: Path, number: int, lines: list):
        self.rel, self.path, self.number, self.lines = rel, path, number, lines

    @property
    def text(self) -> str:
        return self.lines[self.number - 1].decode("utf-8", "replace").rstrip("\r\n")


def _line_error(args, spec: str, problem: str) -> cli.UsageError:
    return cli.UsageError(f"nsit {args.command}: --replaces-line {spec!r}: {problem}")


def _line_targets(project, args, text: str) -> list:
    """Each `--replaces-line '<file>:<line>'`, checked before anything changes; any fault is a usage error.

    The line must be one the refusal for `text` would list, so a shifted number never removes another line.
    """
    specs = getattr(args, "replaces_line", None) or []
    if not specs:
        return []
    root = os.path.realpath(project.root)
    human = {os.path.normpath(os.path.join(root, f.rel)): f for f in scanner.instruction_files(project)}
    targets, seen = [], set()
    for spec in specs:
        file, sep, number = spec.rpartition(":")
        if not sep or not file or not re.fullmatch(r"[0-9]+", number) or int(number) < 1:
            raise _line_error(args, spec, "give <file>:<line>, such as CLAUDE.md:12")
        for base in (str(project.root), root):
            if os.path.isabs(file) and file.startswith(base.rstrip(os.sep) + os.sep):
                file = os.path.relpath(file, base)
        real = os.path.normpath(os.path.join(root, file))
        if os.path.isabs(file) or not real.startswith(root + os.sep):
            raise _line_error(args, spec, "the file is outside the project")
        f = human.get(real)
        if f is None:
            raise _line_error(args, spec, "not a human instruction file (CLAUDE.md, CLAUDE.local.md, AGENTS.md, "
                                          ".claude/rules/*.md); the plugin's own files change through nsit")
        if os.path.realpath(real) != real:
            raise _line_error(args, spec, "it is a symbolic link, or inside one; name the file it points to")
        try:
            lines = Path(real).read_bytes().splitlines(keepends=True)
        except OSError as exc:
            raise _line_error(args, spec, f"cannot read it ({exc.strerror})")
        if int(number) > len(lines):
            raise _line_error(args, spec, f"{f.rel} has {len(lines)} lines")
        target = LineTarget(f.rel, Path(real), int(number), lines)
        listed = {n: sentences for n, _line, sentences in statements(f)}
        if target.number not in listed:
            raise _line_error(args, spec, f"line {target.number} is not an instruction line (a list item or a "
                                          "sentence); front matter, headings, tables, code and blank lines stay")
        if (len(f.lines) != len(lines) or f.lines[target.number - 1] != target.text
                or not any(similarity.related(s, text) for s in listed[target.number])):
            raise _line_error(args, spec, f"{f.rel}:{target.number} is not related to the new rule "
                                          f"({shown(target.text)!r}); name a line the refusal listed")
        if (real, int(number)) not in seen:
            seen.add((real, int(number)))
            targets.append(target)
    return targets


def _without(lines: list, numbers: set) -> bytes:
    """The lines without those numbered; where a removal leaves two blank lines together, one goes too."""
    keep = [i + 1 not in numbers for i in range(len(lines))]
    blank = [not line.strip() for line in lines]
    i = 0
    while i < len(lines):
        if keep[i]:
            i += 1
            continue
        after = i
        while after < len(lines) and not keep[after]:
            after += 1
        if i > 0 and keep[i - 1] and blank[i - 1] and after < len(lines) and blank[after]:
            keep[after] = False
        i = after + 1
    return b"".join(line for line, kept in zip(lines, keep) if kept)


def _remove_lines(project, targets: list, rule: dict) -> list:
    """Take the lines out of their files and keep their old text in the rule's history."""
    if not targets:
        return []
    notes = []
    replaced = list((rule.get("source") or {}).get("replaced_lines") or [])
    for t in targets:
        old = redact(t.text)
        old = old if len(old) <= OLD_TEXT_LIMIT else old[: OLD_TEXT_LIMIT - 1] + "…"
        ledger.history(rule, "replaced-line", f"{t.rel}:{t.number}: {old}")
        replaced.append({"file": t.rel, "line": t.number})
        notes.append(f"Removed {scanner._printable(t.rel)}:{t.number} (its text is kept in {rule['id']}'s "
                     f"history): {shown(t.text)}")
    rule["source"] = dict(rule.get("source") or {}, replaced_lines=replaced)
    by_file: dict = {}
    for t in targets:
        by_file.setdefault(t.path, (t, set()))[1].add(t.number)
    for path, (t, numbers) in by_file.items():
        persist.rewrite_person_file(project, path, _without(t.lines, numbers))
    return notes


def check(project, data: dict, rule: dict, args):
    others = [r for r in ledger.active(data) if r is not rule]
    replaced = _to_replace(data, rule, args)
    targets = _line_targets(project, args, rule["text"])
    duplicates = sorted((r for r in others if similarity.duplicate(r.get("text", ""), rule["text"])),
                        key=lambda r: _scope_key(r) != _scope_key(rule))
    same = duplicates[0] if duplicates and duplicates[0] not in replaced else None
    if same is not None:
        data["rules"][:] = [r for r in data["rules"] if r is not rule]
        _confirm(same, rule)
        added = _add_to(same, rule)
        notes = [f"Already kept as {same['id']}; confirmed again."]
        if added:
            notes = [f"Already kept as {same['id']}; confirmed again, and updated with what this call adds: "
                     f"{', '.join(added)}.", render.rule_line(same)]
        notes += [_replace(old, same) for old in replaced]
        return notes + _remove_lines(project, targets, same)
    force = getattr(args, "force_new", False)
    refusal = []
    if not replaced and not force:
        related = [r for r in others if similarity.related(r.get("text", ""), rule["text"])]
        if related:
            refusal += [RELATED_RULES] + [render.rule_line(r) for r in related] + [RULES_ADVICE]
    if not force and not targets:
        lines = related_lines(project, rule["text"])
        if lines:
            refusal += [RELATED_LINES] + lines + [LINES_ADVICE]
    if refusal:
        raise cli.Refused("\n".join(refusal))
    return [_replace(old, rule) for old in replaced] + _remove_lines(project, targets, rule)


MIN_TOKENS = 4
MAX_CANDIDATES = 1000


def _candidates(scan) -> list:
    """`(file, line, tokens, own, text)`: each list item or sentence of at least MIN_TOKENS tokens in the human files,
    then each rendered kept rule (`own`), at most MAX_CANDIDATES."""
    out = []
    for f in scan.files:
        for number, _line, sentences in statements(f):
            for sentence in sentences:
                tokens = similarity.tokens(sentence)
                if len(tokens) >= MIN_TOKENS:
                    out.append((f.rel, number, tokens, False, sentence))
    for rule in ledger.active(scan.data):
        tokens = similarity.tokens(rule.get("text", ""))
        if len(tokens) >= MIN_TOKENS and render.file_for(scan.project, rule):
            file, number = scanner._rule_location(scan, rule)
            out.append((file, number, tokens, True, rule.get("text", "")))
    return out[:MAX_CANDIDATES]


def cross_file_duplicates(scan) -> list:
    """Near-duplicate lines in two different instruction files; the plugin's own lines are not compared
    with each other (a new rule is checked against them when it is kept)."""
    candidates = _candidates(scan)
    by_size = sorted(range(len(candidates)), key=lambda k: len(candidates[k][2]))
    pairs = set()
    for at, i in enumerate(by_size):
        file_a, _, tokens_a, own_a, text_a = candidates[i]
        for j in by_size[at + 1:]:
            file_b, _, tokens_b, own_b, text_b = candidates[j]
            if len(tokens_a) < similarity.DUPLICATE_AT * len(tokens_b):
                break  # sorted by size: every later set is too big for a Jaccard of DUPLICATE_AT
            if file_a == file_b or (own_a and own_b):
                continue
            if (len(tokens_a & tokens_b) / len(tokens_a | tokens_b) >= similarity.DUPLICATE_AT
                    and similarity.direction(text_a) == similarity.direction(text_b)):
                pairs.add((min(i, j), max(i, j)))
    found, seen = [], set()
    for i, j in sorted(pairs):
        file_a, line_a = candidates[i][:2]
        file_b, line_b = candidates[j][:2]
        if (file_a, line_a, file_b, line_b) not in seen:
            seen.add((file_a, line_a, file_b, line_b))
            found.append(scanner.finding(file_a, line_a,
                                         f"{file_a}:{line_a} and {file_b}:{line_b} say nearly the same thing",
                                         "Keep one"))
    return found


ALWAYS_ON_CAP = 30


def size_notice(ctx):
    count = sum(1 for r in ledger.active(ledger.load(ctx.project)) if render.is_everywhere(r))
    if count <= ALWAYS_ON_CAP:
        return None
    return {"context": f"The always-on project memory holds {count} rules; merge related ones "
                       "(nsit update / nsit retire) to keep it short."}


def replaces_words(rule: dict):
    """`replaces r1, a line of CLAUDE.md`: the rendered line names what it replaced."""
    ids = rule.get("replaces")
    words = [str(i) for i in ids] if isinstance(ids, list) else []
    lines = (rule.get("source") or {}).get("replaced_lines")
    files = sorted({str(x.get("file")) for x in lines if isinstance(x, dict)} if isinstance(lines, list) else ())
    words += [f"a line of {f}" for f in files]
    return f"replaces {', '.join(words)}" if words else None


def register():
    # Last: it rewrites files a person wrote, so every other check has had its chance to refuse.
    rule_check(
        check,
        ("--replaces", "the rule ends the active rule ID and is linked to it (repeatable)",
         {"metavar": "ID", "action": "append"}),
        ("--replaces-line", "the rule outdates this line of a human instruction file: it is removed and "
         "kept in the rule's history (repeatable)", {"metavar": "FILE:LINE", "action": "append"}),
        ("--force-new", "keep the rule next to the related rules or lines it was refused for",
         {"action": "store_true"}),
        order=90,
    )
    rule_words(replaces_words)
    scanner.add_check(cross_file_duplicates)
    on("SessionStart", size_notice, order=96)
