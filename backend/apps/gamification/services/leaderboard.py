"""The leaderboard: XP summed inside the current week or month."""

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.gamification.enums import XpReason
from apps.gamification.models import XpTransaction
from apps.users.models import User


def _window(period: str, moment: datetime) -> tuple[datetime, datetime, str]:
    """The inclusive bounds of the current week or month, in the product's zone."""
    zone = ZoneInfo(settings.LEADERBOARD_TIMEZONE)
    local = moment.astimezone(zone)

    if period == "monthly":
        start = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        next_month = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
        end = next_month - timedelta(seconds=1)
        label = start.strftime("%B %Y")
    else:
        start = local - timedelta(days=local.weekday())
        start = start.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=7) - timedelta(seconds=1)
        label = f"{start:%d %B %Y} to {end:%d %B %Y}"

    return start, end, label


def leaderboard(
    period: str, limit: int, moment: datetime | None = None
) -> dict[str, Any]:
    """E-53: who earned the most XP inside the current window.

    Ranks are positional and dense from 1, because a leaderboard with gaps reads
    as a bug. Ties share an XP total but not a rank: the contract exposes one
    `rank` per row and does not define tie handling, so the tie-break is the
    user id — stable between two calls, which a list sorted only by XP is not.
    """
    moment = moment or timezone.now()
    start, end, label = _window(period, moment)

    rows = (
        XpTransaction.objects.filter(created_at__gte=start, created_at__lte=end)
        .values("user_id")
        .annotate(
            xp_earned=Sum("amount"),
            # An award exists exactly when a quest was paid, and the unique
            # constraint allows one per quest, so this is the same number as
            # counting paid quests without the join.
            quests_completed=Count("id", filter=Q(reason=XpReason.QUEST_PAID)),
        )
        .order_by("-xp_earned", "user_id")[:limit]
    )

    users = User.objects.in_bulk([row["user_id"] for row in rows])
    results = []
    for rank, row in enumerate(rows, start=1):
        user = users[row["user_id"]]
        results.append(
            {
                "rank": rank,
                "user": {
                    "id": str(user.id),
                    "username": user.username,
                    "level": user.level,
                    "trust_score": str(user.trust_score),
                },
                "xp_earned": row["xp_earned"],
                "quests_completed": row["quests_completed"],
            }
        )

    return {
        "period": period,
        "window": {
            "from": start.isoformat(),
            "to": end.isoformat(),
            "timezone": settings.LEADERBOARD_TIMEZONE,
            "label": label,
        },
        "results": results,
    }
