"""Serializers for the quests app, grouped by the resource they serve.

`quest` holds what a publish request accepts and what a quest looks like in a
response, plus the two helpers that print an amount and a deadline the same way
every time. `application` holds what one application looks like. Both are
re-exported here so a caller can import from `apps.quests.serializers` without
knowing the grouping.
"""

from .application import application_payload
from .quest import (
    FUZZY_DECIMAL_PLACES,
    QuestCreateSerializer,
    QuestLocationInputSerializer,
    confirmation_deadline,
    money,
    quest_payload,
)

__all__ = [
    "FUZZY_DECIMAL_PLACES",
    "QuestCreateSerializer",
    "QuestLocationInputSerializer",
    "application_payload",
    "confirmation_deadline",
    "money",
    "quest_payload",
]
