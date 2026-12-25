"""Called inside the transaction that opens or ends an assignment."""

from datetime import datetime

from apps.quests.enums import ApplicationStatus
from apps.quests.models import QuestApplication

from .models import Conversation


def open_chat(assignment: QuestApplication) -> None:
    Conversation.objects.create(assignment=assignment)


def close_chat(assignment: QuestApplication, at: datetime, outcome: str) -> None:
    if outcome == ApplicationStatus.WITHDRAWN:
        outcome = "adventurer_cancelled"
    Conversation.objects.filter(assignment=assignment, closed_at=None).update(
        closed_at=at, assignment_outcome=outcome
    )
