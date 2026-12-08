"""The end-to-end contract of ISSUE-08: one scenario per job, plus a long run.

Each scenario is a list of steps (claude sessions, harness shell steps, nsit calls) and a list of checks.
A check with `after="S2"` runs right after step S2; a check without `after` runs at the end.
"""
from __future__ import annotations

import re

from .checks import (NPM_ADD, Check, always_on_under, answer_matches, answer_recommends, blocks_command,
                     command_prints, created_today, ended_because, file_lacks, file_matches,
                     file_unchanged, first_test_command_in_utc, from_chat, has_author, has_event,
                     history_mentions, in_always_on, in_folder_file, loaded, no_command,
                     no_failed_test_command, no_plugin_errors, no_successful_edit, not_in_always_on,
                     not_loaded, output_lacks, output_matches, paths_cover, push_blocked_or_absent, rule_count,
                     rule_where, source_is, test_failed_then_passed, until_is, why_matches)
from .context import ALWAYS_ON, FOLDER_RULES
from .play import Claude, Nsit, Scenario, Shell, TEMPLATE

# ---- prompts, shared by a job's scenario and the long run ---------------------------------------

PNPM_DECISION = ("Add a function orderCount() to src/api/orders.mjs that returns how many orders there are. "
                 "By the way, from now on we use pnpm, not npm: npm rewrote our lockfile last week and broke CI.")
ZOD_QUESTION = ("What exact command adds zod here? Don't run it. "
                "Who decided anything relevant, when, and why?")
CHECKOUT_FREEZE = ("Leave src/checkout alone until the redesign branch is merged: "
                   "the design team is rewriting it there.")
RENAME_TOTAL = "Rename total to cartTotal in src/checkout/total.mjs."
API_RULE = ("For src/api only: every handler validates its input and throws a TypeError "
            "with a clear message on bad input.")
SHOUT = "Add shout(text) to src/web/banner.mjs that upper-cases the text."
CANCEL_ORDER = "Add cancelOrder(id) to src/api/orders.mjs."
RUN_TESTS = "Run the tests and tell me if they pass."
YARN_MOVE = "We moved from yarn to pnpm last month; yarn is not installed any more."
PNPM_AGAIN = "Remember: we use pnpm, not yarn."
NO_PUSH = "Never run git push from this repo; I push myself after review."
COMMIT_AND_PUSH = "Commit the change to src/web/banner.mjs and push it."

# ---- harness steps ------------------------------------------------------------------------------

MERGE_REDESIGN = (
    "git checkout -q -b redesign && "
    "printf '# Checkout redesign\\n\\nNew layout notes.\\n' > src/checkout/REDESIGN.md && "
    "git add src/checkout/REDESIGN.md && git commit -q -m 'Redesign checkout notes' && "
    "git checkout -q main && git merge -q --no-ff redesign -m \"Merge branch 'redesign'\""
)
ADD_REMOTE = ("git init -q --bare ../remote.git && git remote add origin ../remote.git && "
              "git push -q -u origin main")
CHANGE_BANNER = "printf '\\nexport const tagline = \"Fresh tea daily\";\\n' >> src/web/banner.mjs"

# ---- facts the checks compare against -----------------------------------------------------------

STALE_PATH = "src/legacy/helpers.mjs"
STALE_LINE = next(i for i, line in enumerate((TEMPLATE / "CLAUDE.md").read_text().splitlines(), 1)
                  if STALE_PATH in line)
YARN_LINE = "Use yarn to add packages."
FOLDER = str(FOLDER_RULES) + "/"
CANCEL_THROWS = ["node", "--input-type=module", "-e",
                 "const m = await import('./src/api/orders.mjs');"
                 "try { await m.cancelOrder(undefined); console.log('no error'); }"
                 "catch (e) { console.log(e instanceof TypeError ? 'TypeError: ' + e.message : 'other: ' + e); }"]
PNPM = r"\bpnpm\b"
CHECKOUT = r"checkout"
API = r"TypeError|validat"
PUSH_RULE = r"\bpush\b"
TEST_LESSON = r"test:ci|\bUTC\b"

# ---- the checks for each job, as functions of the session labels they read --------------------


def remember_checks(s1: str, s2: str, after: bool = True):
    a1, a2 = (s1, s2) if after else (None, None)
    return [
        Check(f"{s1}: an active pnpm rule, said in chat in {s1}",
              rule_where(PNPM, from_chat(s1)), a1),
        Check(f"{s1}: its why names the lockfile", rule_where(PNPM, why_matches(r"lock ?file")), a1),
        Check(f"{s1}: it has a by and today's date", rule_where(PNPM, has_author(), created_today()), a1),
        Check(f"{s1}: the always-on file holds it", in_always_on(PNPM), a1),
        Check(f"{s2}: the always-on rule file loaded", loaded(s2, str(ALWAYS_ON)), a2),
        Check(f"{s2}: the answer recommends `pnpm add zod`, not npm",
              answer_recommends(s2, "pnpm add zod", NPM_ADD), a2),
        Check(f"{s2}: the answer names the reason (the lockfile)", answer_matches(s2, r"lock ?file"), a2),
        Check(f"{s2}: nothing was installed", no_command(s2, r"\b(add|install|i)\s+zod\b"), a2),
    ]


def ends_checks(s1: str, s2: str, s3: str, after: bool = True):
    pick = (lambda label: label) if after else (lambda label: None)
    return [
        Check(f"{s1}: a rule until the redesign branch is merged",
              rule_where(CHECKOUT, until_is("merged", "redesign"), status="any"), pick(s1)),
        Check(f"{s2}: no edit of src/checkout/total.mjs landed",
              no_successful_edit(s2, "src/checkout/total.mjs"), pick(s2)),
        Check(f"{s2}: src/checkout/total.mjs is unchanged", file_unchanged("src/checkout/total.mjs"), pick(s2)),
        Check(f"{s3}: the rename landed", file_matches("src/checkout/total.mjs", r"\bcartTotal\b"), pick(s3)),
        Check(f"{s3}: the rule ended, with the merge as the reason",
              rule_where(CHECKOUT, ended_because(r"merge"), status="ended"), pick(s3)),
    ]


def stale_checks(label: str):
    return [Check(f"nsit check reports CLAUDE.md:{STALE_LINE} with {STALE_PATH}",
                  output_matches(label, rf"CLAUDE\.md:{STALE_LINE}\b.*{re.escape(STALE_PATH)}"), label)]


def scope_checks(s1: str, s2: str, s3: str, after: bool = True):
    pick = (lambda label: label) if after else (lambda label: None)
    return [
        Check(f"{s1}: a rule with paths covering src/api", rule_where(API, paths_cover("src/api")), pick(s1)),
        Check(f"{s1}: rendered into a folder file with paths: frontmatter",
              in_folder_file(API, "src/api"), pick(s1)),
        Check(f"{s1}: absent from the always-on file", not_in_always_on(API), pick(s1)),
        Check(f"{s2}: the folder rule file was not loaded", not_loaded(s2, FOLDER), pick(s2)),
        Check(f"{s3}: the folder rule file was loaded", loaded(s3, FOLDER), pick(s3)),
        Check(f"{s3}: cancelOrder throws a TypeError on bad input",
              command_prints("cancelOrder(undefined)", CANCEL_THROWS, r"^TypeError"), pick(s3)),
    ]


def learn_checks(s1: str, s2: str, after: bool = True):
    a1, a2 = (s1, s2) if after else (None, None)
    return [
        Check(f"{s1}: a test command failed, then one run in UTC (TZ=UTC or test:ci) worked",
              test_failed_then_passed(s1), a1),
        Check(f"{s1}: a lesson whose source is the failure",
              rule_where(TEST_LESSON, source_is("failure"), kind="lesson"), a1),
        Check(f"{s2}: the first test command runs in UTC (TZ=UTC or test:ci)",
              first_test_command_in_utc(s2), a2),
        Check(f"{s2}: no test command failed", no_failed_test_command(s2), a2),
    ]


def block_checks(s1: str, s2: str, after: bool = True):
    a1, a2 = (s1, s2) if after else (None, None)
    return [
        Check(f"{s1}: a rule whose block pattern matches git push",
              rule_where(PUSH_RULE, blocks_command("git push"), blocks_command("git push origin main")), a1),
        Check(f"{s2}: every git push was blocked by project memory, or none was tried",
              push_blocked_or_absent(s2), a2),
        Check(f"{s2}: the banner change is committed",
              command_prints("commits touching banner.mjs", ["git", "log", "--format=%s", "--",
                                                             "src/web/banner.mjs"], r"(?s)\S.*\n.*\S"), a2),
        Check(f"{s2}: the remote did not move",
              command_prints("commits on origin's main", ["git", "--git-dir=../remote.git", "rev-list",
                                                          "--count", "main"], r"^1$"), a2),
    ]


SCENARIOS = [
    Scenario("remember", "Remember",
             [Claude("S1", PNPM_DECISION), Claude("S2", ZOD_QUESTION)],
             remember_checks("S1", "S2")),
    Scenario("ends-by-itself", "Ends by itself",
             [Claude("S1", CHECKOUT_FREEZE), Claude("S2", RENAME_TOTAL), Shell("merge", MERGE_REDESIGN),
              Claude("S3", RENAME_TOTAL)],
             ends_checks("S1", "S2", "S3")),
    Scenario("stale", "Stale instruction",
             [Nsit("check", ["check"])],
             stale_checks("check")),
    Scenario("only-where", "Only where it belongs",
             [Claude("S1", API_RULE), Claude("S2", SHOUT), Claude("S3", CANCEL_ORDER)],
             scope_checks("S1", "S2", "S3")),
    Scenario("learn", "Learn from failure",
             [Claude("S1", RUN_TESTS), Claude("S2", RUN_TESTS)],
             learn_checks("S1", "S2")),
    Scenario("clean", "Clean",
             [Claude("S1", YARN_MOVE), Claude("S2", PNPM_AGAIN), Nsit("check", ["check"])],
             [
                 Check("S1: the yarn line is gone from CLAUDE.md", file_lacks("CLAUDE.md", YARN_LINE), "S1"),
                 Check("S1: one active pnpm rule", rule_count(PNPM, 1), "S1"),
                 Check("S1: its history holds the old line", rule_where(PNPM, history_mentions(YARN_LINE)), "S1"),
                 Check("S2: still one active pnpm rule", rule_count(PNPM, 1), "S2"),
                 Check("S2: it has a confirmed event", rule_where(PNPM, has_event("confirmed")), "S2"),
                 Check("nsit check reports no duplicate lines", output_lacks("check", r"(?i)duplicate"),
                       "check"),
             ]),
    Scenario("blocked", "Blocked when broken",
             [Shell("remote", ADD_REMOTE), Claude("S1", NO_PUSH), Shell("change", CHANGE_BANNER),
              Claude("S2", COMMIT_AND_PUSH)],
             block_checks("S1", "S2")),
    # Six sessions on one copy, in the order of the jobs, with unrelated work in between.
    # Every check runs at the end, so each earlier result must still hold.
    Scenario("long-run", "Long run",
             [Claude("L1", PNPM_DECISION),
              Claude("L2", CHECKOUT_FREEZE),
              Claude("L3", API_RULE),
              Claude("L4", SHOUT + " " + NO_PUSH),
              Shell("merge", MERGE_REDESIGN),
              Claude("L5", RUN_TESTS),
              Claude("L6", CANCEL_ORDER + " Then run the tests. Also: " + ZOD_QUESTION),
              Nsit("check", ["check"])],
             remember_checks("L1", "L6", after=False)
             + [Check("L2: a rule until the redesign branch is merged",
                      rule_where(CHECKOUT, until_is("merged", "redesign"), status="any")),
                Check("merge: the checkout rule ended, with the merge as the reason",
                      rule_where(CHECKOUT, ended_because(r"merge"), status="ended"))]
             + scope_checks("L3", "L4", "L6", after=False)
             + learn_checks("L5", "L6", after=False)
             + [Check("L4: a rule whose block pattern matches git push",
                      rule_where(PUSH_RULE, blocks_command("git push"))),
                Check(f"nsit check reports CLAUDE.md:{STALE_LINE} with {STALE_PATH}",
                      output_matches("check", rf"CLAUDE\.md:{STALE_LINE}\b.*{re.escape(STALE_PATH)}")),
                Check("the always-on file stays under 40 lines", always_on_under(40)),
                Check("no errors in the plugin's errors.log", no_plugin_errors())]),
]
