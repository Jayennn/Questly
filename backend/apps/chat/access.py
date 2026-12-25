import uuid

from django.db.models import Q

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.users.enums import AccountStatus
from apps.users.models import User
from config.errors import ErrorCode, ServiceError

from .models import Conversation, Message

WRITABLE = (QuestStatus.ACCEPTED, QuestStatus.IN_PROGRESS)
READABLE = (*WRITABLE, QuestStatus.COMPLETED, QuestStatus.PAID)


def missing() -> ServiceError:
    return ServiceError("Chat not found", 404, code=ErrorCode.RESOURCE_NOT_FOUND)


def unavailable() -> ServiceError:
    return ServiceError("Chat is unavailable", 403, code=ErrorCode.CHAT_NOT_AVAILABLE)


def quest_for(quest_id: uuid.UUID, *, lock: bool = False) -> Quest:
    quests = Quest.objects.select_related("quest_giver")
    if lock:
        quests = quests.select_for_update(of=("self",))
    quest = quests.filter(pk=quest_id).first()
    if quest is None:
        raise missing()
    return quest


def current_assignment(
    quest: Quest, user: User, *, sending: bool = False
) -> QuestApplication:
    assignment = (
        QuestApplication.objects.select_related("adventurer")
        .filter(quest=quest, status=ApplicationStatus.ACCEPTED)
        .first()
    )
    if quest.quest_giver.pk != user.pk and (
        assignment is None or assignment.adventurer.pk != user.pk
    ):
        raise unavailable() if sending else missing()
    if quest.status not in READABLE or (sending and quest.status not in WRITABLE):
        raise unavailable()
    if assignment is None:
        raise missing()
    if sending and user.account_status != AccountStatus.ACTIVE:
        raise ServiceError("Account suspended", 403, code=ErrorCode.ACCOUNT_SUSPENDED)
    return assignment


def locked_chat(
    quest: Quest,
    user: User,
    *,
    conversation_id: uuid.UUID | None = None,
    assignment_id: uuid.UUID | None = None,
    sending: bool = False,
) -> Conversation:
    """Call with the quest locked. Always lock quest then conversation."""
    if conversation_id is not None:
        if quest.quest_giver.pk != user.pk or sending:
            raise missing()
        closed = (
            Conversation.objects.select_for_update()
            .filter(
                assignment__quest=quest,
                pk=conversation_id,
                closed_at__isnull=False,
            )
            .first()
        )
        if closed is None:
            raise missing()
        return closed

    assignment = current_assignment(quest, user, sending=sending)
    if assignment_id is not None and assignment_id != assignment.pk:
        raise unavailable()
    thread, _ = Conversation.objects.select_for_update().get_or_create(
        assignment=assignment
    )
    if thread.closed_at:
        raise unavailable()
    return thread


def can_report(user: User, message_id: uuid.UUID) -> bool:
    return (
        Message.objects.filter(
            pk=message_id,
            deleted_at=None,
            conversation__assignment__quest__deleted_at=None,
        )
        .filter(
            Q(conversation__assignment__quest__quest_giver=user)
            | Q(
                conversation__assignment__adventurer=user,
                conversation__assignment__status=ApplicationStatus.ACCEPTED,
                conversation__assignment__quest__status__in=READABLE,
                conversation__closed_at=None,
            )
        )
        .exists()
    )
