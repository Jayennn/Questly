"""E-38's body: the ratings on one quest."""

import uuid
from typing import Any

from django.utils import timezone

from apps.quests.enums import QuestStatus
from apps.quests.models import Quest
from apps.ratings.models import Rating
from apps.users.models import User
from config.errors import ErrorCode, ServiceError

from .access import participants_for, window_for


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
        raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)

    giver, adventurer = participants_for(quest)
    participant_ids = {giver.id} | ({adventurer.id} if adventurer else set())
    if user.id not in participant_ids:
        raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)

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
