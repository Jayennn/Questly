"""A quest and the applications made to it.

One module per concept, re-exported here because `apps.quests.models` is the name
Django, the migrations and every caller already use. The split is for
navigation; the import path stays.

- `quest` — `Quest`, its manager, and the bounds the database enforces.
- `application` — `QuestApplication`, one Adventurer's application to one quest.
- `evidence` — `QuestEvidence`, the photos that back a completion (E-34).

They are two modules rather than one because they are two tables with two
lifetimes: an application is created against a quest that already exists, and the
`Quest` module is where the managers and the amount bounds live. `QuestApplication`
imports `Quest` and not the other way round, so the dependency has one direction.
"""

from .application import QuestApplication
from .evidence import EvidenceModeration, QuestEvidence
from .quest import (
    MAX_LEVEL,
    MAX_PAYMENT_AMOUNT,
    MIN_LEVEL,
    MIN_PAYMENT_AMOUNT,
    LiveQuestManager,
    Quest,
)
from .tip import Tip

__all__ = [
    "MAX_LEVEL",
    "MAX_PAYMENT_AMOUNT",
    "MIN_LEVEL",
    "MIN_PAYMENT_AMOUNT",
    "EvidenceModeration",
    "LiveQuestManager",
    "Quest",
    "QuestApplication",
    "QuestEvidence",
    "Tip",
]
