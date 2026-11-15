"""Who may rate, and when: the quest's participants and its rating window."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.users.models import User
from config.errors import ErrorCode, ServiceError


@dataclass(frozen=True)
class RatingWindow:
    opens_at: datetime
    closes_at: datetime

    def is_open(self, moment: datetime) -> bool:
        return self.opens_at <= moment <= self.closes_at


def window_for(quest: Quest) -> RatingWindow:
    """The rating window of a paid quest.

    Refuses a quest that is not paid: without `paid_at` there is no window, and
    inventing one would let a participant rate work that may still be rejected.
    """
    if quest.status != QuestStatus.PAID or quest.paid_at is None:
        raise ServiceError(
            "This quest is not open for rating", 403, code=ErrorCode.QUEST_NOT_RATEABLE
        )
    opens = quest.paid_at
    return RatingWindow(
        opens_at=opens,
        closes_at=opens + timedelta(days=settings.RATING_WINDOW_DAYS),
    )


def participants_for(quest: Quest) -> tuple[User, User | None]:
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
