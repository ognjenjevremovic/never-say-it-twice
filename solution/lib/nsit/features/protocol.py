"""Session start: bring the rule files up to date and tell Claude how memory works here."""
from __future__ import annotations

from .. import ledger, persist, state
from ..paths import LEDGER, RULE_FILE
from ..registry import on

PROTOCOL = f"""\
never-say-it-twice keeps this project's memory. Kept rules load from {RULE_FILE}, and folder rules from \
{RULE_FILE.with_suffix('')}/; each line says why, who, when and where it came from. The full record is \
{LEDGER}, changed only through nsit.

Worth recording, at the moment it is said: a decision, preference, convention, name or correction from the \
person, even in passing ("use pnpm", "we call customers members", "leave checkout alone until the redesign ships").

A rule is recorded with: nsit remember '<the rule as one sentence>' --why '<their reason>'
Arguments go in single quotes (an apostrophe inside is written '\\''). When no reason was given, the reason is 'reason not given'; reasons are not \
invented. --quote '<their words>' keeps what they said; --by '<name>' credits someone other than the git user. \
The plugin approves an nsit call that is its own command, so it runs without a permission prompt; \
one chained with `;`, `&&` or a pipe waits for the person's approval instead.

Other commands: nsit learn '<what works>' --why '<what failed>' keeps a lesson after a failed command and the one \
that worked; nsit retire <id> --why '<reason>' ends a rule; --until 'merged:<branch>' ends one \
by itself; nsit update <id> changes one; nsit help lists every option."""


def refresh(ctx):
    persist.ensure_state(ctx.project)
    state.prune(ctx.project)
    with ledger.transaction(ctx.project):
        pass  # a transaction re-renders the rule files under the ledger lock
    return None


def protocol(ctx):
    return {"context": PROTOCOL}


def register():
    on("SessionStart", refresh, order=0)
    on("SessionStart", protocol, order=90)
