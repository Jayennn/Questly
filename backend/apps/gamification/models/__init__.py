"""XP as events, not a counter.

`User.experience` is a projection of the rows here, the same way `wallet` derives
balances from ledger entries and `verification_status` follows the newest
submission. Two sources of truth for "how much XP has this account earned" is how
they disagree, and the leaderboard is exactly the read that would expose the
disagreement: it sums events in a time window, which a stored total cannot answer
at all.

One module per concept, re-exported here because `apps.gamification.models` is the
name Django, the migrations and every caller already use.

- `xp` — `XpTransaction`, one award of XP to one account.
"""

from .xp import XpTransaction

__all__ = [
    "XpTransaction",
]
