"""One account's derived numbers, and the single recompute that produces them."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.gamification.models import XpTransaction
from apps.users.models import User

from .trust import TrustInputs, TrustScore, compute_trust, inputs_for
from .xp import award_quest_xp, level_for


@dataclass(frozen=True)
class GamificationState:
    """One account's derived numbers, as of this recompute."""

    experience: int
    level: int
    current_level_min_xp: int
    next_level_min_xp: int | None
    trust: TrustScore
    inputs: TrustInputs
    recalculated_at: datetime


def recalculate(user: User) -> GamificationState:
    """Rebuild the cached columns from stored events.

    Called on every trigger that can move a number: a quest reaching `paid`, a
    rating being submitted, and — once they exist — an assignment ending in
    `withdrawn` or `timed_out`. One function means one formula.
    """
    experience = (
        XpTransaction.objects.filter(user=user).aggregate(total=Sum("amount"))["total"]
        or 0
    )
    inputs = inputs_for(user)
    trust = compute_trust(inputs)
    level, current_min, next_min = level_for(experience)

    now = timezone.now()
    # Written only when a value actually moved: `profile()` recomputes on every
    # read, and a GET that rewrites the row every time is a write amplification
    # nobody asked for.
    if (
        user.experience != experience
        or user.level != level
        or user.trust_score != trust.score
    ):
        user.experience = experience
        user.level = level
        user.trust_score = trust.score
        user.save(update_fields=["experience", "level", "trust_score", "updated_at"])

    return GamificationState(
        experience=experience,
        level=level,
        current_level_min_xp=current_min,
        next_level_min_xp=next_min,
        trust=trust,
        inputs=inputs,
        recalculated_at=now,
    )


def record_quest_paid(quest: Any, adventurer: User) -> GamificationState:
    """Award the XP and refresh the Adventurer's derived numbers.

    Called from the one place a quest becomes `paid`, so both the manual
    confirmation and the auto-release sweep reach it.
    """
    with transaction.atomic():
        award_quest_xp(quest, adventurer)
        return recalculate(adventurer)
