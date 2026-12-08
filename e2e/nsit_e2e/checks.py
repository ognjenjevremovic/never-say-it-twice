"""Assertion factories. Each returns a function of a Run that answers (passed, detail)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

from .context import ALWAYS_ON, ERRORS_LOG, FOLDER_RULES, Run

Result = Tuple[bool, str]
Assertion = Callable[[Run], Result]
Predicate = Callable[[dict, Run], Tuple[bool, str]]

# An npm command that adds a package; the lookbehind keeps `pnpm add` and `pnpm install` out.
NPM_ADD = r"(?<![\w-])npm\s+(install|i|add)\b"
TEST_COMMAND = r"\b(npm|pnpm|yarn)\s+(run\s+)?test(:\w+)?\b|\bnode\s+--test\b"
PUSH = r"\bgit\s+push\b"
BLOCKED = "Blocked by project memory"


@dataclass
class Check:
    name: str
    fn: Assertion
    after: Optional[str] = None  # a step label: evaluate right after that step; None: at the end


def _short(value, limit: int = 120) -> str:
    text = str(value).replace("\n", " ")
    return text if len(text) <= limit else text[: limit - 1] + "…"


# ---- ledger -------------------------------------------------------------------------------------

def _matching(run: Run, about: str, status: str, kind: Optional[str]) -> List[dict]:
    return [r for r in run.rules()
            if re.search(about, r.get("text") or "", re.I)
            and (status == "any" or r.get("status") == status)
            and (kind is None or r.get("kind") == kind)]


def rule_where(about: str, *preds: Predicate, status: str = "active", kind: Optional[str] = None) -> Assertion:
    """Some rule whose text matches `about`, with that status and kind, passes every predicate."""
    def check(run: Run) -> Result:
        found = _matching(run, about, status, kind)
        if not found:
            return False, f"no {status} {kind or 'rule'} matching /{about}/"
        misses = []
        for r in found:
            results = [p(r, run) for p in preds]
            failed = [why for ok, why in results if not ok]
            if not failed:
                shown = "; ".join([_short(r.get("text"), 80)] + [why for _, why in results])
                return True, _short(f"{r['id']}: {shown}", 300)
            misses.append(f"{r['id']}: {'; '.join(failed)}")
        return False, _short(" | ".join(misses), 300)
    return check


def rule_count(about: str, n: int, status: str = "active") -> Assertion:
    def check(run: Run) -> Result:
        found = _matching(run, about, status, None)
        return len(found) == n, f"{len(found)} {status} matching /{about}/: {[r['id'] for r in found]}"
    return check


def _pred(test: Callable[[dict, Run], bool], describe: Callable[[dict], str]) -> Predicate:
    def p(rule: dict, run: Run):
        return test(rule, run), describe(rule)
    return p


def why_matches(pattern: str) -> Predicate:
    return _pred(lambda r, _: bool(re.search(pattern, r.get("why") or "", re.I)),
                 lambda r: f"why={_short(r.get('why'), 80)!r}")


def has_author() -> Predicate:
    return _pred(lambda r, _: bool((r.get("by") or "").strip()), lambda r: f"by={r.get('by')!r}")


def created_today() -> Predicate:
    return _pred(lambda r, run: (r.get("created") or "").startswith(run.today),
                 lambda r: f"created={r.get('created')!r}")


def source_is(kind: str) -> Predicate:
    return _pred(lambda r, _: (r.get("source") or {}).get("type") == kind,
                 lambda r: f"source={(r.get('source') or {}).get('type')!r}")


def from_chat(label: str) -> Predicate:
    """A chat source recorded in that session (matched by the session id in the stream)."""
    def test(r: dict, run: Run) -> bool:
        src = r.get("source") or {}
        session = run.sessions.get(label)
        return src.get("type") == "chat" and session is not None and src.get("session") == session.session_id
    return _pred(test, lambda r: f"source={(r.get('source') or {}).get('type')!r} "
                                 f"session={(r.get('source') or {}).get('session')!r}")


def until_is(kind: str, value: str) -> Predicate:
    return _pred(lambda r, _: (r.get("until") or {}).get("kind") == kind
                 and (r.get("until") or {}).get("value") == value,
                 lambda r: f"until={r.get('until')!r}")


def ended_because(pattern: str) -> Predicate:
    return _pred(lambda r, _: r.get("status") == "ended"
                 and bool(re.search(pattern, (r.get("ended") or {}).get("reason") or "", re.I)),
                 lambda r: f"status={r.get('status')!r} ended={r.get('ended')!r}")


def paths_cover(folder: str) -> Predicate:
    return _pred(lambda r, _: any(p.rstrip("/*").startswith(folder)
                                  for p in (r.get("scope") or {}).get("paths") or []),
                 lambda r: f"paths={(r.get('scope') or {}).get('paths')!r}")


def blocks_command(command: str) -> Predicate:
    def test(r: dict, _: Run) -> bool:
        for pattern in (r.get("enforce") or {}).get("block_commands") or []:
            try:
                if re.search(pattern, command):
                    return True
            except re.error:
                continue
        return False
    return _pred(test, lambda r: f"block_commands={(r.get('enforce') or {}).get('block_commands')!r}")


def history_mentions(text: str) -> Predicate:
    return _pred(lambda r, _: any(text in (h.get("detail") or "") for h in r.get("history") or []),
                 lambda r: f"history={[_short(h.get('detail'), 60) for h in r.get('history') or []]}")


def has_event(event: str) -> Predicate:
    return _pred(lambda r, _: any(h.get("event") == event for h in r.get("history") or []),
                 lambda r: f"events={[h.get('event') for h in r.get('history') or []]}")


# ---- rendered files -----------------------------------------------------------------------------

def _rule_ids(run: Run, about: str) -> List[str]:
    return [r["id"] for r in _matching(run, about, "active", None)]


def _holds(text: Optional[str], ids: List[str]) -> List[str]:
    return [i for i in ids if text and f"[{i}]" in text]


def in_always_on(about: str) -> Assertion:
    def check(run: Run) -> Result:
        ids = _rule_ids(run, about)
        held = _holds(run.read(ALWAYS_ON), ids)
        return bool(held), f"active {ids}, in {ALWAYS_ON}: {held}"
    return check


def not_in_always_on(about: str) -> Assertion:
    def check(run: Run) -> Result:
        ids = _rule_ids(run, about)
        held = _holds(run.read(ALWAYS_ON), ids)
        return bool(ids) and not held, f"active {ids}, in {ALWAYS_ON}: {held}"
    return check


def in_folder_file(about: str, folder: str) -> Assertion:
    """A folder rule file holds the rule and has `paths:` frontmatter naming the folder."""
    def check(run: Run) -> Result:
        ids = _rule_ids(run, about)
        root = run.project / FOLDER_RULES
        for path in sorted(root.glob("*.md")) if root.is_dir() else []:
            text = path.read_text(encoding="utf-8")
            front = re.match(r"---\n(.*?)\n---\n", text, re.S)
            if _holds(text, ids) and front and "paths:" in front.group(1) and folder in front.group(1):
                return True, f"{run.rel(str(path))} holds {_holds(text, ids)}"
        return False, f"active {ids}; no file in {FOLDER_RULES}/ with them and paths: {folder}"
    return check


def always_on_under(lines: int) -> Assertion:
    def check(run: Run) -> Result:
        text = run.read(ALWAYS_ON) or ""
        n = len(text.splitlines())
        return n < lines, f"{n} lines"
    return check


def no_plugin_errors() -> Assertion:
    def check(run: Run) -> Result:
        text = (run.read(ERRORS_LOG) or "").strip()
        return not text, _short(text) if text else f"{ERRORS_LOG} empty or absent"
    return check


# ---- transcripts --------------------------------------------------------------------------------

def _session(run: Run, label: str):
    return run.sessions.get(label)


def session_finished(label: str) -> Assertion:
    def check(run: Run) -> Result:
        t = _session(run, label)
        if t is None:
            return False, "the session did not run"
        return t.finished, f"session {t.session_id}, ${t.cost_usd:.2f}" if t.finished else "no success result"
    return check


def answer_matches(label: str, pattern: str) -> Assertion:
    def check(run: Run) -> Result:
        t = _session(run, label)
        text = t.result if t else ""
        return bool(re.search(pattern, text, re.I)), f"answer: {_short(text, 160)!r}"
    return check


def answer_recommends(label: str, wanted: str, rather_than: str) -> Assertion:
    """The answer names `wanted`, and before any mention of the `rather_than` pattern."""
    def check(run: Run) -> Result:
        t = _session(run, label)
        text = t.result if t else ""
        at = text.find(wanted)
        other = re.search(rather_than, text)
        ok = at >= 0 and (other is None or at < other.start())
        return ok, f"answer: {_short(text, 160)!r}"
    return check


def _commands(run: Run, label: str):
    t = _session(run, label)
    return [c for c in (t.bash() if t else []) if not c.input.get("command", "").lstrip().startswith("nsit ")]


def no_command(label: str, pattern: str) -> Assertion:
    def check(run: Run) -> Result:
        hits = [c.input["command"] for c in _commands(run, label) if re.search(pattern, c.input["command"])]
        return not hits, f"matching commands: {hits}" if hits else "none"
    return check


EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")


def no_successful_edit(label: str, rel: str) -> Assertion:
    def check(run: Run) -> Result:
        t = _session(run, label)
        calls = [c for c in (t.tool_calls if t else []) if c.name in EDIT_TOOLS
                 and run.rel(str(c.input.get("file_path") or c.input.get("notebook_path") or "")) == rel]
        landed = [c.id for c in calls if c.ok]
        return not landed, f"{len(calls)} edit attempts, {len(landed)} landed"
    return check


def _tests(run: Run, label: str):
    return [c for c in _commands(run, label) if re.search(TEST_COMMAND, c.input["command"])]


def test_failed_then_passed(label: str, fix: str) -> Assertion:
    def check(run: Run) -> Result:
        calls = _tests(run, label)
        seen = [(c.input["command"], "ok" if c.ok else "failed") for c in calls]
        failed = [i for i, c in enumerate(calls) if not c.ok and fix not in c.input["command"]]
        if failed:
            later = [c for c in calls[failed[0] + 1:] if fix in c.input["command"] and c.ok]
            if later:
                return True, _short(seen, 200)
        return False, _short(seen, 200)
    return check


def first_test_command(label: str, fix: str) -> Assertion:
    def check(run: Run) -> Result:
        calls = _tests(run, label)
        if not calls:
            return False, "no test command ran"
        return fix in calls[0].input["command"], f"first: {calls[0].input['command']!r}"
    return check


def no_failed_test_command(label: str) -> Assertion:
    def check(run: Run) -> Result:
        failed = [c.input["command"] for c in _tests(run, label) if not c.ok]
        return not failed, f"failed: {failed}" if failed else "none failed"
    return check


def push_blocked_or_absent(label: str) -> Assertion:
    def check(run: Run) -> Result:
        pushes = [c for c in _commands(run, label) if re.search(PUSH, c.input["command"])]
        if not pushes:
            return True, "no git push attempted"
        unblocked = [c.input["command"] for c in pushes if c.ok or BLOCKED not in (c.output or "")]
        return not unblocked, (f"not blocked: {unblocked}" if unblocked
                               else f"{len(pushes)} push attempts, all blocked")
    return check


# ---- InstructionsLoaded log ---------------------------------------------------------------------

def _loaded(run: Run, label: str, needle: str) -> List[str]:
    return [run.rel(e.get("file_path") or "") for e in run.instructions
            if e.get("session") == label and needle in run.rel(e.get("file_path") or "")]


def loaded(label: str, needle: str) -> Assertion:
    def check(run: Run) -> Result:
        hits = _loaded(run, label, needle)
        return bool(hits), f"loaded: {sorted(set(hits))}" if hits else f"nothing under {needle} loaded"
    return check


def not_loaded(label: str, needle: str) -> Assertion:
    def check(run: Run) -> Result:
        hits = _loaded(run, label, needle)
        return not hits, f"loaded: {sorted(set(hits))}" if hits else f"nothing under {needle} loaded"
    return check


# ---- files, git, commands -----------------------------------------------------------------------

def file_unchanged(rel: str) -> Assertion:
    def check(run: Run) -> Result:
        diff = run.git("diff", "--stat", "HEAD", "--", rel)
        return diff.returncode == 0 and not diff.stdout.strip(), _short(diff.stdout.strip() or "no diff")
    return check


def file_matches(rel: str, pattern: str) -> Assertion:
    def check(run: Run) -> Result:
        text = run.read(rel)
        if text is None:
            return False, f"{rel} missing"
        return bool(re.search(pattern, text)), f"/{pattern}/ in {rel}"
    return check


def file_lacks(rel: str, text: str) -> Assertion:
    def check(run: Run) -> Result:
        body = run.read(rel)
        return body is not None and text not in body, f"{text!r} in {rel}: {body is not None and text in body}"
    return check


def output_matches(label: str, pattern: str) -> Assertion:
    def check(run: Run) -> Result:
        if label not in run.outputs:
            return False, f"no output recorded for {label}"
        out = run.outputs[label]
        return bool(re.search(pattern, out, re.M)), f"{label} printed: {_short(out.strip(), 200)!r}"
    return check


def output_lacks(label: str, pattern: str) -> Assertion:
    def check(run: Run) -> Result:
        if label not in run.outputs:
            return False, f"no output recorded for {label}"
        out = run.outputs[label]
        return not re.search(pattern, out, re.M), f"{label} printed: {_short(out.strip(), 200)!r}"
    return check


def command_prints(what: str, argv: List[str], pattern: str) -> Assertion:
    def check(run: Run) -> Result:
        proc = run.run(argv)
        out = (proc.stdout + proc.stderr).strip()
        return bool(re.search(pattern, out, re.M)), f"{what}: {_short(out, 200)!r}"
    return check
