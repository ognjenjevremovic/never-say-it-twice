"""Session start: bring the rule files up to date and tell Claude how memory works here."""
from __future__ import annotations

from .. import ledger, persist, state
from ..paths import LEDGER, RULE_FILE
from ..registry import on

# The one session-start text: what the memory is and how it is used. Notices (ended rules, stale
# instructions, repeated failures, size) come from their features as separate short paragraphs.
PROTOCOL = f"""\
never-say-it-twice keeps this project's memory. Kept rules load from {RULE_FILE} (always) and from \
{RULE_FILE.with_suffix('')}/*.md, which load in their folders; each line says why, who, when and where \
it came from. The record is {LEDGER}, changed only through nsit.

Worth recording at once, even when said in passing: a decision, preference, convention, name or correction \
from the person.

`nsit` runs as its own command in Bash, which the plugin approves without a permission prompt; one chained \
with `;`, `&&` or a pipe waits for the person's approval. Arguments go in single quotes (an apostrophe \
inside is written '\\''). Reasons are not invented.

nsit remember '<the rule, one sentence>' --why '<their reason, or: reason not given>'
- Scope: --paths 'src/api/**' (those folders), --when-command '\\bmigrate\\b' (before such a command), \
--when-prompt 'release' (next to such a task).
- End by itself: --until 'merged:<branch>' | 'tag:<glob>' | 'version:>=x.y.z' | 'date:YYYY-MM-DD' | \
'exists:<path>' | 'gone:<path>' | 'commit:<text>'.
- Enforce "never" rules: --block-command '<regex>', --block-paths '<glob>'; --detect-command '<regex>' \
reminds on the first break and blocks from the second.
- Clean: --replaces <id> for an earlier rule it changes, --replaces-line <file>:<line> for a hand-written \
line it outdates, --force-new to keep both.
- --quote '<their words>', --by '<name>' when not the git user.

After a failed command is solved: nsit learn '<what works>' --why '<what failed>'.
Also: nsit retire <id> --why '<reason>', nsit update <id>, nsit list, nsit help."""


def refresh(ctx):
    persist.ensure_state(ctx.project)
    state.prune(ctx.project)
    with ledger.transaction(ctx.project):
        pass  # a transaction re-renders the rule files under the ledger lock
    return None


HOME_NOTICE = ("never-say-it-twice: not writing rules into your home folder; start Claude Code in a "
               "project folder")


def protocol(ctx):
    return {"context": PROTOCOL}


def home_notice(ctx):
    return {"context": HOME_NOTICE} if ctx.project.is_home else None


def register():
    on("SessionStart", refresh, order=0)
    on("SessionStart", protocol, order=90)
    on("SessionStart", home_notice, order=91)
