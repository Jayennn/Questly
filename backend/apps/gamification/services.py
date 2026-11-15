"""XP, level, and Trust Score — all derived from stored events.

Three rules shape this module:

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
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone

from apps.gamification.enums import XpReason
from apps.gamification.models import XpTransaction
from apps.users.models import User

TWO_PLACES = Decimal("0.01")
PERCENT = Decimal(100)
MAX_RATING = Decimal(5)


def _quantize(value: Decimal) -> Decimal:
    """Two decimals, half-up — the rounding every published score uses."""
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


# --------------------------------------------------------------------------- XP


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


# ------------------------------------------------------------------ trust score


@dataclass(frozen=True)
class TrustInputs:
    """The three facts the Trust Score is computed from."""

    completed_paid: int
    cancelled_after_approval: int
    rating_average: Decimal


@dataclass(frozen=True)
class TrustScore:
    rating_average: Decimal
    rating_percentage: Decimal
    completion_rate: Decimal
    score: Decimal


def compute_trust(inputs: TrustInputs) -> TrustScore:
    """The locked formula (Spec §13.1, contract §13.2).

    The rating is normalised to a percentage before weighting. Multiplying a 1-5
    value by 0.6 and adding a 0-100 rate caps the score at 43, which is not a
    number a Quest Giver can interpret; converting both to percentages produces
    the 0-100 scale the product documents.
    """
    attempts = inputs.completed_paid + inputs.cancelled_after_approval
    completion_rate = (
        _quantize(Decimal(inputs.completed_paid) / Decimal(attempts) * PERCENT)
        if attempts
        else Decimal("0.00")
    )
    rating_percentage = _quantize(inputs.rating_average / MAX_RATING * PERCENT)
    score = _quantize(
        rating_percentage * Decimal(str(settings.TRUST_RATING_WEIGHT))
        + completion_rate * Decimal(str(settings.TRUST_COMPLETION_WEIGHT))
    )
    return TrustScore(
        rating_average=_quantize(inputs.rating_average),
        rating_percentage=rating_percentage,
        completion_rate=completion_rate,
        score=score,
    )


def inputs_for(user: User) -> TrustInputs:
    """Gather the three facts for one account from stored rows.

    Imported inside the function because `ratings` and `quests` both reach back
    here — ratings to recompute a reviewee after a review, quests to award XP at
    payment — and a module-level import in both directions is a cycle.
    """
    from apps.quests.enums import ApplicationStatus, QuestStatus
    from apps.quests.models import Quest, QuestApplication
    from apps.ratings.models import Rating

    completed_paid = (
        Quest.objects.filter(
            status=QuestStatus.PAID,
            applications__adventurer=user,
            applications__status=ApplicationStatus.ACCEPTED,
        )
        .distinct()
        .count()
    )

    cancelled_after_approval = QuestApplication.objects.filter(
        adventurer=user,
        status__in=(ApplicationStatus.WITHDRAWN, ApplicationStatus.TIMED_OUT),
    ).count()

    average = Rating.objects.filter(reviewee=user).aggregate(value=Avg("score"))[
        "value"
    ]
    rating_average = (
        _quantize(Decimal(average)) if average is not None else Decimal("0.00")
    )

    return TrustInputs(
        completed_paid=completed_paid,
        cancelled_after_approval=cancelled_after_approval,
        rating_average=rating_average,
    )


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


# --------------------------------------------------------------------- reading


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
