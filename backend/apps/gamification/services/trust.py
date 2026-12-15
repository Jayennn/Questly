"""The Trust Score: a formula over three stored facts."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db.models import Avg, Count

from apps.users.models import User

TWO_PLACES = Decimal("0.01")
PERCENT = Decimal(100)
MAX_RATING = Decimal(5)
# EC-22: Anti-wash trading cap — at most 2 completed quests from the same
# Quest Giver count toward an Adventurer's Trust Score completion volume.
MAX_TRUST_QUESTS_PER_PAIR = 2


def _quantize(value: Decimal) -> Decimal:
    """Two decimals, half-up — the rounding every published score uses."""
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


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

    pair_counts = (
        Quest.objects.filter(
            status=QuestStatus.PAID,
            applications__adventurer=user,
            applications__status=ApplicationStatus.ACCEPTED,
        )
        .values("quest_giver_id")
        .annotate(n=Count("id", distinct=True))
    )
    completed_paid = sum(
        min(int(row["n"]), MAX_TRUST_QUESTS_PER_PAIR) for row in pair_counts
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
