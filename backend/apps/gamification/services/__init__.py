"""XP, level, and Trust Score — all derived from stored events.

Three rules shape this package:

1. **Nothing is a counter.** `User.experience` is the sum of `XpTransaction`
   amounts; the level is the highest configured threshold that sum reaches; the
   Trust Score is arithmetic over paid quests, cancelled assignments, and
   received ratings. Every exposed number can be recomputed from rows, which is
   what makes `User.level`, `User.experience` and `User.trust_score` caches
   rather than a second source of truth.
2. **The formula is configuration.** Weights, thresholds and the XP award live in
   settings so a product decision does not become a code change.
3. **The recompute is one function.** A quest reaching `paid`, a rating being
   submitted, and a future nightly reconciliation all call `recalculate`, so the
   three triggers cannot produce three slightly different scores.

One module per concern, re-exported here because `apps.gamification.services` is
the name every caller already uses:

- `xp` — the award, and the level table it feeds.
- `trust` — the Trust Score formula and the facts it reads.
- `state` — `recalculate`, and the one place a quest becoming `paid` writes.
- `profile` — E-52's body.
- `leaderboard` — XP summed inside the current window.

`profile` and `leaderboard` are reads but stay here: `profile` is the recompute
plus its rendering, and `leaderboard` is a windowed aggregate with dense ranking.
Neither is a query a selector could answer, and `profile` writes back the cache
columns, so it is a write as much as a read.
"""

from .leaderboard import leaderboard
from .profile import profile
from .state import GamificationState, recalculate, record_quest_paid
from .trust import TrustInputs, TrustScore, compute_trust, inputs_for
from .xp import award_quest_xp, level_for

__all__ = [
    "GamificationState",
    "TrustInputs",
    "TrustScore",
    "award_quest_xp",
    "compute_trust",
    "inputs_for",
    "leaderboard",
    "level_for",
    "profile",
    "recalculate",
    "record_quest_paid",
]
