"""E-52's body: the profile, computed rather than read from the cache."""

from typing import Any

from django.conf import settings

from apps.gamification.models import XpTransaction
from apps.users.models import User

from .state import recalculate


def profile(user: User) -> dict[str, Any]:
    """E-52's body, computed rather than read from the cache.

    Recomputed on read so the response and its components can never disagree: a
    cached score with freshly counted inputs is exactly the inconsistency this
    module exists to prevent. The write-back keeps the column honest for the
    endpoints that read `User.trust_score` directly.
    """
    state = recalculate(user)
    history = list(
        XpTransaction.objects.filter(user=user).order_by("-created_at", "id")[:20]
    )
    return {
        "xp": state.experience,
        "level": state.level,
        "level_thresholds": {
            "current_level_min_xp": state.current_level_min_xp,
            "next_level_min_xp": state.next_level_min_xp,
        },
        "level_thresholds_configured": True,
        "trust_score": str(state.trust.score),
        "trust_score_components": {
            "rating_average": str(state.trust.rating_average),
            "rating_percentage": str(state.trust.rating_percentage),
            "rating_weight": float(settings.TRUST_RATING_WEIGHT),
            "completion_rate": str(state.trust.completion_rate),
            "completion_weight": float(settings.TRUST_COMPLETION_WEIGHT),
            "formula": (
                "round_half_up(rating_percentage * "
                f"{float(settings.TRUST_RATING_WEIGHT):g} + completion_rate * "
                f"{float(settings.TRUST_COMPLETION_WEIGHT):g}, 2)"
            ),
        },
        "completion_rate": str(state.trust.completion_rate),
        "completed_quests": state.inputs.completed_paid,
        "cancelled_after_approval": state.inputs.cancelled_after_approval,
        # Badges need a catalogue this build does not have; an empty list is the
        # truthful answer rather than a placeholder award.
        "badges": [],
        "xp_history": {
            "results": [
                {
                    "quest_id": str(row.quest_id) if row.quest_id else None,
                    "amount": row.amount,
                    "reason": row.reason,
                    "created_at": row.created_at.isoformat(),
                }
                for row in history
            ],
            "has_more": XpTransaction.objects.filter(user=user).count() > len(history),
        },
        "recalculated_at": state.recalculated_at.isoformat(),
    }
