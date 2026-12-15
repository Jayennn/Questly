"""Submitting a rating: the write, and the validation in front of it."""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.gamification.services import GamificationState, recalculate
from apps.notifications.enums import NotificationType
from apps.notifications.services import notify
from apps.quests.models import Quest
from apps.ratings.models import MAX_REVIEW_LENGTH, MAX_SCORE, MIN_SCORE, Rating
from apps.users.models import User
from config.errors import ErrorCode, ServiceError

from .access import RatingWindow, participants_for, window_for


@dataclass(frozen=True)
class SubmitResult:
    rating: Rating
    reviewee: User
    state: GamificationState
    trust_before: Any
    window: RatingWindow


def _validated_score(raw: Any) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int):
        # A string "5" is a client bug, not a rating: accepting it would mean
        # accepting "5.5" next.
        raise ServiceError(
            "Rating invalid",
            400,
            {"score": ["must be an integer from 1 to 5"]},
            code=ErrorCode.RATING_INVALID,
        )
    if not MIN_SCORE <= raw <= MAX_SCORE:
        raise ServiceError(
            "Rating invalid",
            400,
            {"score": [f"must be between {MIN_SCORE} and {MAX_SCORE}"]},
            code=ErrorCode.RATING_INVALID,
        )
    return raw


def _validated_review(raw: Any) -> str:
    if raw is None:
        return ""
    if not isinstance(raw, str):
        raise ServiceError(
            "Rating invalid",
            400,
            {"review": ["must be a string"]},
            code=ErrorCode.RATING_INVALID,
        )
    review = raw.strip()
    if len(review) > MAX_REVIEW_LENGTH:
        raise ServiceError(
            "Rating invalid",
            400,
            {"review": [f"must not exceed {MAX_REVIEW_LENGTH} characters"]},
            code=ErrorCode.RATING_INVALID,
        )
    return review


def submit(user: User, quest_id: uuid.UUID, data: Mapping[str, Any]) -> SubmitResult:
    """Rate the counterparty on a paid quest."""
    quest = Quest.objects.select_related("quest_giver").filter(id=quest_id).first()
    if quest is None:
        raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)

    # Paid first: an unpaid quest has no rating window, and "not open for
    # rating" is a more useful refusal than "no adventurer yet" for a quest
    # nobody has worked.
    window = window_for(quest)

    giver, adventurer = participants_for(quest)
    if adventurer is None:
        # A paid quest always has one; without it there is nobody to rate, which
        # is a data fault rather than a client error.
        raise ServiceError(
            "This quest has no accepted adventurer",
            409,
            code=ErrorCode.QUEST_NO_ASSIGNED_ADVENTURER,
        )

    # A non-participant gets 404, not 403: whether this quest exists, who worked
    # it, and that it was paid is not something a stranger needs to learn. The
    # contract's E-37 table lists 403 here, which contradicts its own §3.6.3
    # ("a private resource answers 404"); the general rule wins.
    if user.id not in (giver.id, adventurer.id):
        raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)

    # One-way performance rating: only the Quest Giver rates the Adventurer's
    # work; Adventurers use the quest report endpoint (E-41) for issues.
    if user.id != giver.id:
        raise ServiceError(
            "Only the Quest Giver can rate the Adventurer's work",
            403,
            code=ErrorCode.QUEST_NOT_RATEABLE,
        )

    reviewee = adventurer
    score = _validated_score(data.get("score"))
    review = _validated_review(data.get("review"))

    moment = timezone.now()
    if not window.is_open(moment):
        raise ServiceError(
            "The rating window for this quest has closed",
            410,
            code=ErrorCode.RATING_WINDOW_CLOSED,
        )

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
        raise ServiceError(
            "You have already rated this quest",
            409,
            code=ErrorCode.RATING_ALREADY_EXISTS,
        ) from exc

    # SD-013: the person being rated learns there is feedback. Written after the
    # rating's own transaction block, so a rating that failed to store is never
    # announced; the push still waits for any outer commit (`notify`).
    notify(
        recipient=reviewee,
        type=NotificationType.NEW_RATING,
        payload={
            "quest_id": quest.id,
            "rating_id": rating.id,
            "score": rating.score,
        },
    )

    return SubmitResult(
        rating=rating,
        reviewee=reviewee,
        state=state,
        trust_before=trust_before,
        window=window,
    )
