"""Enforcement: a rule can name the action that breaks it, and that action is reminded, then blocked.

"Never" rules (`--block-command`, `--block-paths`) block from the start. Detected rules
(`--detect-command`) remind on the first break and block from the second, across sessions.
"""
from __future__ import annotations

import argparse
import os
import re

from .. import globs, guard, ledger, patterns
from ..persist import log_error
from ..redact import redact
from ..registry import on, rule_check, rule_option, rule_sentence
from . import expiry


def _regex(value: str) -> str:
    """Patterns are validated, never redacted: a redacted pattern would match something else."""
    try:
        patterns.check_one_line(value, "a regular expression")
        if not value.strip():
            raise ValueError("the pattern must not be empty")
        re.compile(value)
        return patterns.check_secret_free(value)
    except re.error as exc:
        raise argparse.ArgumentTypeError(f"not a valid regular expression ({exc}): {value!r}")
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc))


def _globs(value: str) -> list:
    try:
        return globs.parse(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc))


def _set_mode(enforce: dict) -> None:
    enforce["mode"] = "block" if enforce["block_commands"] or enforce["block_paths"] else "remind"


def _store(key: str, flatten: bool = False):
    def apply(rule: dict, values: list) -> None:
        enforce = rule["enforce"]
        enforce[key] = [v for group in values for v in group] if flatten else list(values)
        _set_mode(enforce)
    return apply


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?", "…")) else text + "."


COMMAND_LIMIT = 200
ESCALATE_AT = 2


def _date_of(rule: dict, event: str) -> str:
    for item in reversed(rule.get("history") or []):
        if item.get("event") == event:
            return str(item.get("at", ""))[:10]
    return ""


def block_reason(rule: dict) -> str:
    rid = rule.get("id")
    why = str(rule.get("why", "")).strip().rstrip(".")
    enforce = rule.get("enforce") or {}
    since = ""
    if enforce.get("breaks"):
        since = f"Blocked since {_date_of(rule, 'escalated')} after {enforce['breaks']} breaks. "
    return (
        f"Blocked by project memory rule {rid}: {_sentence(str(rule.get('text', '')))} "
        f"Why: {why} ({rule.get('by') or 'the person'}, {str(rule.get('created', ''))[:10]}). "
        f"{since}If the rule is wrong or over: nsit update {rid} … or nsit retire {rid} --why '…'."
    )


def reminder(rule: dict) -> str:
    why = str(rule.get("why", "")).strip().rstrip(".")
    return (f"This command breaks project memory rule {rule.get('id')}: "
            f"{_sentence(str(rule.get('text', '')))} Why: {why}. One more break and it will be blocked.")


def _patterns(rule: dict, key: str) -> list:
    values = (rule.get("enforce") or {}).get(key)
    return [v for v in values if isinstance(v, str)] if isinstance(values, list) else []


def _search(patterns: list, command: str) -> bool:
    for pattern in patterns:
        try:
            if re.search(pattern, command):
                return True
        except re.error:
            continue
    return False


def _blocks(rule: dict, command: str) -> bool:
    if _search(_patterns(rule, "block_commands"), command):
        return True
    in_block_mode = (rule.get("enforce") or {}).get("mode") == "block"
    return in_block_mode and _search(_patterns(rule, "detect_commands"), command)


def _detects(rule: dict, command: str) -> bool:
    return (rule.get("enforce") or {}).get("mode") != "block" and \
        _search(_patterns(rule, "detect_commands"), command)


def _count_breaks(ctx, rule_ids: list, command: str) -> tuple:
    """Record a break on each detected rule, deciding again under the lock.

    Returns (rules blocking already, rules escalated now, rules still reminding)."""
    blocking, escalated, reminded = [], [], []
    with ledger.transaction(ctx.project) as data:
        for rid in rule_ids:
            rule = ledger.find(data, rid)
            if rule is None or rule.get("status") != "active":
                continue
            if _blocks(rule, command):  # another hook call escalated it since we looked
                blocking.append(dict(rule))
                continue
            if not _detects(rule, command):
                continue
            enforce = rule["enforce"]
            enforce["breaks"] = int(enforce.get("breaks") or 0) + 1
            ledger.history(rule, "broken", ledger.cap(redact(command), COMMAND_LIMIT))
            if enforce["breaks"] >= ESCALATE_AT:
                enforce["mode"] = "block"
                ledger.history(rule, "escalated", f"broken {enforce['breaks']} times; now blocked")
                escalated.append(dict(rule))
            else:
                reminded.append(dict(rule))
    return blocking, escalated, reminded


def check_bash(ctx):
    if ctx.event.get("tool_name") != "Bash":
        return None
    tool_input = ctx.event.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or guard.is_own_command(command):
        return None
    rules, ended = expiry.unended(ctx.project, [r for r in ledger.active(ledger.load(ctx.project))
                                                if _blocks(r, command) or _detects(r, command)])
    ended_notice = {"context": "\n".join(ended)} if ended else {}
    denied = [r for r in rules if _blocks(r, command)]
    if denied:  # the command will not run, so it breaks nothing
        return {**ended_notice, "permission": "deny", "final": True,
                "reason": "\n\n".join(block_reason(r) for r in denied)}
    detected = [r["id"] for r in rules if _detects(r, command)]
    blocking, escalated, reminded = _count_breaks(ctx, detected, command) if detected else ([], [], [])
    reasons = [block_reason(r) for r in blocking]
    reasons += [block_reason(r) + " It was broken twice, so it is now blocked." for r in escalated]
    if reasons:
        return {**ended_notice, "permission": "deny", "final": True, "reason": "\n\n".join(reasons)}
    context = ended + [reminder(r) for r in reminded]
    return {"context": "\n\n".join(context)} if context else None


FILE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")


def _inside(path: str, root: str) -> str | None:
    rel = os.path.relpath(path, root)
    return None if rel in (os.curdir, os.pardir) or rel.startswith(os.pardir + os.sep) else rel


def project_paths(ctx, value) -> list:
    """The tool's file relative to the project root, by the name used and with symlinks resolved.

    Empty when the file resolves outside the project."""
    if not isinstance(value, str) or not value.strip():
        return []
    roots = [os.path.realpath(str(ctx.project.root)), os.path.abspath(str(ctx.project.root))]
    joined = os.path.join(roots[0], os.path.expanduser(value))
    resolved = _inside(os.path.realpath(joined), roots[0])  # follows a symlink before its `..`
    if resolved is None:
        return []
    named = os.path.normpath(joined)
    lexical = next((rel for rel in (_inside(named, root) for root in roots) if rel), None)
    return [p for p in dict.fromkeys((lexical, resolved)) if p]


def case_insensitive(root: str) -> bool:
    """Whether the project's filesystem ignores case: the root, recased, is the same folder.

    NSIT_CASE_INSENSITIVE=1 or 0 overrides the check."""
    forced = os.environ.get("NSIT_CASE_INSENSITIVE")
    if forced in ("0", "1"):
        return forced == "1"
    for recased in (root.upper(), root.lower()):
        if recased != root:
            try:
                return os.path.samefile(root, recased)
            except OSError:
                return False
    return False


def _path_blocked(ctx, rule: dict, paths: list, fold) -> bool:
    for glob in _patterns(rule, "block_paths"):
        try:
            if any(globs.matches(p, [fold(glob)]) for p in paths):
                return True
        except (ValueError, re.error) as exc:  # a hand-edited ledger: skip this glob, keep the rest
            log_error(ctx.project, f"rule {rule.get('id')} glob {glob!r}", exc)
    return False


def check_paths(ctx):
    if ctx.event.get("tool_name") not in FILE_TOOLS:
        return None
    tool_input = ctx.event.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    paths = [p for k in ("file_path", "notebook_path") for p in project_paths(ctx, tool_input.get(k))]
    if not paths:
        return None
    fold = str.casefold if case_insensitive(os.path.realpath(str(ctx.project.root))) else str
    paths = [fold(p) for p in paths]
    denied, ended = expiry.unended(ctx.project, [r for r in ledger.active(ledger.load(ctx.project))
                                                 if _path_blocked(ctx, r, paths, fold)])
    answer = {"context": "\n".join(ended)} if ended else {}
    if denied:
        answer.update(permission="deny", final=True, reason="\n\n".join(block_reason(r) for r in denied))
    return answer or None


def command_words(pattern: str) -> str:
    """A pattern that is only words reads as "`npm` commands"; any other is shown as the regex."""
    core = re.sub(r"^(?:\^|\\b)+", "", pattern)
    core = re.sub(r"(?:\\b|\$|\\s)+$", "", core)
    core = re.sub(r"\\s\+?|\\ ", " ", core)
    if re.search(r"(?<!\\)[.*+?()\[\]{}|^$]|\\[A-Za-z0-9]", core):
        return f"commands matching `{pattern}`"
    core = re.sub(r"\\(.)", r"\1", core)
    if re.fullmatch(r"[^\s`]+(?: [^\s`]+)*", core):
        return f"`{core}` commands"
    return f"commands matching `{pattern}`"


def enforced_sentence(rule: dict):
    enforce = rule.get("enforce") or {}
    if enforce.get("mode") != "block":
        return None
    things = [command_words(p) for p in _patterns(rule, "block_commands") + _patterns(rule, "detect_commands")]
    things += [f"writes to `{g}`" for g in _patterns(rule, "block_paths")]
    if not things:
        return None
    listed = things[0] if len(things) == 1 else ", ".join(things[:-1]) + " and " + things[-1]
    return f"Enforced: {listed} are blocked."


# "Never" wording: a forbidding word, then `run`/`use` and a command, or a back-ticked command.
_FORBIDS = re.compile(r"\b(?:never|don['\u2019]t|do\s+not|stop|no\s+more)\s+(?:(?:run|use|running|using)\b\s*)?",
                      re.IGNORECASE)
_TICKED = re.compile(r"`([^`\n]+)`")
_WORD = re.compile(r"[A-Za-z][\w.:-]*")
# Programs a plain word may name; a command after a word not on this list is not guessed.
KNOWN_PROGRAMS = frozenset(
    "git npm pnpm yarn bun npx pnpx bunx node deno python python3 pip pip3 uv poetry pipenv docker kubectl "
    "helm terraform make cargo go gh brew apt apt-get sudo rm curl wget ssh scp rsync jest vitest pytest "
    "eslint prettier tsc vite next prisma rails rake bundle gradle mvn dotnet composer mix".split())
# Programs whose second word (a subcommand) belongs in the pattern.
WITH_SUBCOMMAND = frozenset(
    "git npm pnpm yarn bun docker kubectl helm terraform make cargo go gh brew apt apt-get pip pip3 uv "
    "poetry prisma bundle mix dotnet composer".split())
NOT_SUBCOMMANDS = frozenset(
    "to for in on at by as with without when while unless and or again anymore directly ever here there "
    "the a an this that it from into before after instead locally manually".split())
_SPECIAL = set(".^$*+?{}[]\\|()")
NO_SUGGESTION = "<a regex for the command>"


def _pattern(words: list) -> str:
    body = r"\s+".join("".join("\\" + c if c in _SPECIAL else c for c in w) for w in words)
    return r"\b" + body + (r"\b" if re.match(r"\w", words[-1][-1:]) else "")


def _named(rest: str, said_run_or_use: bool) -> str | None:
    """The pattern for the command right after the forbidding words, "" when one is meant but cannot be
    named, or None when the words do not forbid a command."""
    ticked = _TICKED.match(rest)
    if ticked:
        words = ticked.group(1).split()
        return _pattern(words) if words and "'" not in ticked.group(1) else ""
    if not said_run_or_use:
        return None
    words = _WORD.findall(rest.split(",")[0].split(";")[0])[:2]
    if not words or words[0].lower() not in KNOWN_PROGRAMS:
        return ""
    program = words[0].lower()
    if (len(words) > 1 and program in WITH_SUBCOMMAND and re.fullmatch(r"[a-z][a-z0-9:_-]*", words[1])
            and words[1] not in NOT_SUBCOMMANDS and rest.split()[1:2] == [words[1]]):
        return _pattern([program, words[1]])
    return _pattern([program])


def suggestion(text: str) -> str | None:
    """The `--block-command` value to suggest for a rule that forbids a command, `NO_SUGGESTION` when it
    forbids one that cannot be named, or None when it forbids none."""
    for match in _FORBIDS.finditer(text):
        said = bool(re.search(r"(?:run|use|running|using)\s*$", match.group(0), re.IGNORECASE))
        pattern = _named(text[match.end():], said)
        if pattern is not None:
            return pattern or NO_SUGGESTION
    return None


def suggest_enforcement(project, data: dict, rule: dict, args):
    """A "never" rule kept without enforcement stays a reminder; say how to make it a block. It never
    blocks on its own."""
    enforce = rule.get("enforce") or {}
    if any(enforce.get(k) for k in ("block_commands", "block_paths", "detect_commands")):
        return None
    pattern = suggestion(str(rule.get("text") or ""))
    if pattern is None:
        return None
    return [f"To enforce it, run: nsit update {rule['id']} --block-command '{pattern}'"]


def register():
    # After the clean check (90): only a rule that is really added gets the suggestion.
    rule_check(suggest_enforcement, order=95)
    rule_option("--block-command", "block Bash commands matching this regex (repeatable)",
                _store("block_commands"), action="append", type=_regex, metavar="REGEX",
                dest="block_command")
    rule_option("--block-paths", "block Write and Edit of files matching these globs",
                _store("block_paths", flatten=True), action="append", type=_globs,
                metavar="GLOB[,GLOB...]", dest="block_paths")
    rule_option("--detect-command", "remind on the first Bash command matching this regex, "
                "block from the second (repeatable)",
                _store("detect_commands"), action="append", type=_regex, metavar="REGEX",
                dest="detect_command")
    rule_sentence(enforced_sentence)
    on("PreToolUse", check_bash, order=30)
    on("PreToolUse", check_paths, order=30)
