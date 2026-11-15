"""The award itself, and the level table it feeds."""

from typing import Any

from django.conf import settings

from apps.gamification.enums import XpReason
from apps.gamification.models import XpTransaction
from apps.users.models import User


def level_for(xp: int) -> tuple[int, int, int | None]:
    """The level an XP total reaches, with the threshold it sits on and the next.

    Returns `(level, current_level_min_xp, next_level_min_xp)`. The third value is
    `None` at the top configured level, which is what the client needs to render
    "max level" without knowing the table.
    """
    table = list(settings.LEVEL_XP_THRESHOLDS)
    level = 1
    current = table[0]
    following: int | None = table[1] if len(table) > 1 else None

    for index, minimum in enumerate(table):
        if xp < minimum:
            break
        level = index + 1
        current = minimum
        following = table[index + 1] if index + 1 < len(table) else None

    return level, current, following


def award_quest_xp(quest: Any, adventurer: User) -> XpTransaction:
    """Give the Adventurer their XP for a paid quest, once.

    Idempotent through the database constraint rather than a read-then-write
    check: the confirmation endpoint and the auto-release sweep can race, and two
    concurrent `exists()` checks would both pass.
    """
    xp, _ = XpTransaction.objects.get_or_create(
        user=adventurer,
        quest=quest,
        reason=XpReason.QUEST_PAID,
        defaults={"amount": settings.XP_PER_PAID_QUEST},
    )
    return xp
