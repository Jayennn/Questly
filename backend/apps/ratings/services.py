"""Submitting and reading ratings.

The window and the participant check are the two rules that matter:

- **Only a `paid` quest accepts a rating.** Before payment there is nothing to
  judge; the work may still be refused.
- **Only the two participants, and only the counterparty.** The reviewee is
  derived from who is calling, so a rating can never be aimed at a third party.

The window closes `RATING_WINDOW_DAYS` after `paid_at` (FR-035). A closed window
answers `410` rather than deleting anything, so "this participant never rated" is
still observable — which is what a support question about a low score needs.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.gamification.services import GamificationState, recalculate
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.ratings.models import MAX_REVIEW_LENGTH, MAX_SCORE, MIN_SCORE, Rating
from apps.users.models import User
from config.errors import ServiceError


@dataclass(frozen=True)
class RatingWindow:
    opens_at: datetime
    closes_at: datetime

    def is_open(self, moment: datetime) -> bool:
        return self.opens_at <= moment <= self.closes_at


@dataclass(frozen=True)
class SubmitResult:
    rating: Rating
    reviewee: User
    state: GamificationState
    trust_before: Any
    window: RatingWindow


def window_for(quest: Quest) -> RatingWindow:
    """The rating window of a paid quest.

    Refuses a quest that is not paid: without `paid_at` there is no window, and
    inventing one would let a participant rate work that may still be rejected.
    """
    if quest.status != QuestStatus.PAID or quest.paid_at is None:
        raise ServiceError("This quest is not open for rating", 403)
    opens = quest.paid_at
    return RatingWindow(
        opens_at=opens,
        closes_at=opens + timedelta(days=settings.RATING_WINDOW_DAYS),
    )


def _participants(quest: Quest) -> tuple[User, User | None]:
    """The Quest Giver and the accepted Adventurer, if there is one.

    The Adventurer is `None` only for a quest that never got one. Returning it
    rather than raising keeps the caller's error order under its own control: a
    quest that is not paid must answer "not open for rating" before it complains
    about a missing adventurer, which is the state every freshly published quest
    is in.
    """
    application = (
        QuestApplication.objects.filter(quest=quest, status=ApplicationStatus.ACCEPTED)
        .select_related("adventurer")
        .first()
    )
    return quest.quest_giver, application.adventurer if application else None


def _validated_score(raw: Any) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int):
        # A string "5" is a client bug, not a rating: accepting it would mean
        # accepting "5.5" next.
        raise ServiceError(
            "Rating invalid",
            400,
            {"score": ["must be an integer from 1 to 5"]},
        )
    if not MIN_SCORE <= raw <= MAX_SCORE:
        raise ServiceError(
            "Rating invalid",
            400,
            {"score": [f"must be between {MIN_SCORE} and {MAX_SCORE}"]},
        )
    return raw


def _validated_review(raw: Any) -> str:
    if raw is None:
        return ""
    if not isinstance(raw, str):
        raise ServiceError("Rating invalid", 400, {"review": ["must be a string"]})
    review = raw.strip()
    if len(review) > MAX_REVIEW_LENGTH:
        raise ServiceError(
            "Rating invalid",
            400,
            {"review": [f"must not exceed {MAX_REVIEW_LENGTH} characters"]},
        )
    return review


def submit(user: User, quest_id: uuid.UUID, data: Mapping[str, Any]) -> SubmitResult:
    """Rate the counterparty on a paid quest."""
    quest = Quest.objects.select_related("quest_giver").filter(id=quest_id).first()
    if quest is None:
        raise ServiceError("Quest not found", 404)

    # Paid first: an unpaid quest has no rating window, and "not open for
    # rating" is a more useful refusal than "no adventurer yet" for a quest
    # nobody has worked.
    window = window_for(quest)

    giver, adventurer = _participants(quest)
    if adventurer is None:
        # A paid quest always has one; without it there is nobody to rate, which
        # is a data fault rather than a client error.
        raise ServiceError("This quest has no accepted adventurer", 409)

    # A non-participant gets 404, not 403: whether this quest exists, who worked
    # it, and that it was paid is not something a stranger needs to learn. The
    # contract's E-37 table lists 403 here, which contradicts its own §3.6.3
    # ("a private resource answers 404"); the general rule wins.
    if user.id not in (giver.id, adventurer.id):
        raise ServiceError("Quest not found", 404)

    reviewee = adventurer if user.id == giver.id else giver
    score = _validated_score(data.get("score"))
    review = _validated_review(data.get("review"))

    moment = timezone.now()
    if not window.is_open(moment):
        raise ServiceError("The rating window for this quest has closed", 410)

    trust_before = reviewee.trust_score

    try:
        with transaction.atomic():
            rating = Rating.objects.create(
                quest=quest,
                reviewer=user,
                reviewee=reviewee,
                score=score,
                review=review,
            )
            # Recomputed in the same transaction as the row: a score that moved
            # without its rating being visible would be a number nobody can
            # explain.
            state = recalculate(reviewee)
    except IntegrityError as exc:
        # The unique constraint is the authority on "already rated". A read-first
        # check would let two concurrent submissions both pass it.
        raise ServiceError("You have already rated this quest", 409) from exc

    return SubmitResult(
        rating=rating,
        reviewee=reviewee,
        state=state,
        trust_before=trust_before,
        window=window,
    )


def read(user: User, quest_id: uuid.UUID) -> dict[str, Any]:
    """E-38: the ratings on one quest, oldest first.

    Visible to both participants as soon as a rating is submitted — the
    specification defines no double-blind delay.

    A quest that is not `paid` answers an empty list with a null window rather
    than refusing: nothing can have been rated yet, and a participant reading
    before payment is asking a question with a true, boring answer. Refusing
    would also make the read's status codes differ from the contract, which lists
    only 401, 403 and 404 for this endpoint.
    """
    quest = Quest.objects.filter(id=quest_id).first()
    if quest is None:
        raise ServiceError("Quest not found", 404)

    giver, adventurer = _participants(quest)
    participant_ids = {giver.id} | ({adventurer.id} if adventurer else set())
    if user.id not in participant_ids:
        raise ServiceError("Quest not found", 404)

    ratings = list(Rating.objects.filter(quest=quest).select_related("reviewer"))
    moment = timezone.now()
    window = window_for(quest) if quest.status == QuestStatus.PAID else None

    return {
        "results": [
            {
                "id": str(rating.id),
                "reviewer": {
                    "id": str(rating.reviewer.id),
                    "username": rating.reviewer.username,
                },
                "score": rating.score,
                "review": rating.review,
                "created_at": rating.created_at.isoformat(),
            }
            for rating in ratings
        ],
        "window": (
            {
                "opens_at": window.opens_at.isoformat(),
                "closes_at": window.closes_at.isoformat(),
                "is_open": window.is_open(moment),
                "my_rating_submitted": any(
                    rating.reviewer_id == user.id for rating in ratings
                ),
            }
            if window is not None
            else None
        ),
        "bounded": True,
        "max_items": 2,
    }
