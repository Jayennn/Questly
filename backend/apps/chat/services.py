import uuid
from functools import partial
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.models import AuditAction
from apps.moderation.models import (
    ModerationAction,
    ModerationActionType,
    ReportResolution,
    ReportTargetType,
)
from apps.moderation.services.reports import resolve_for_decision
from apps.notifications.enums import NotificationType
from apps.notifications.services import notify, notify_many
from apps.quests.enums import QuestStatus
from apps.users.models import User
from config.errors import ErrorCode, ServiceError
from config.storage import evidence_storage

from . import content
from .access import current_assignment, locked_chat, missing, quest_for, unavailable
from .models import Conversation, Message
from .serializers import message_payload


def _advance(thread: Conversation) -> int:
    thread.latest_seq += 1
    thread.save(update_fields=["latest_seq"])
    return thread.latest_seq


def _event(row: Message) -> dict[str, Any]:
    return {
        "quest_id": row.conversation.assignment.quest.pk,
        "assignment_id": row.conversation.assignment.pk,
        "conversation_id": row.conversation.pk,
        "message_id": row.pk,
        "seq": row.seq,
    }


def _announce(row: Message) -> None:
    assignment = row.conversation.assignment
    giver = assignment.quest.quest_giver
    other = assignment.adventurer if row.sender.pk == giver.pk else giver
    if other.pk != row.sender.pk and not row.conversation.closed_at:
        notify(recipient=other, type=NotificationType.NEW_MESSAGE, payload=_event(row))


def send(user: User, quest_id: uuid.UUID, data: dict[str, Any]) -> dict[str, Any]:
    quest = quest_for(quest_id)
    if data.get("file") and quest.status in (QuestStatus.COMPLETED, QuestStatus.PAID):
        current_assignment(quest, user)
        raise ServiceError(
            "This chat is read-only", 400, code=ErrorCode.VALIDATION_ERROR
        )
    assignment = current_assignment(quest, user, sending=True)
    if data.get("assignment_id", assignment.pk) != assignment.pk:
        raise unavailable()
    body = data["body"]
    image = content.decode(data["file"]) if data.get("file") else None
    status, engine = content.assess(body, image)
    message_id = uuid.uuid4()
    key = (
        content.store(f"chat/{assignment.pk}/{message_id}.{image.extension}", image)
        if image
        else ""
    )
    try:
        with transaction.atomic():
            thread = locked_chat(
                quest_for(quest_id, lock=True),
                user,
                assignment_id=assignment.pk,
                sending=True,
            )
            client_id = data.get("client_id")
            if client_id:
                existing = Message.objects.filter(
                    conversation=thread, sender=user, client_id=client_id
                ).first()
                if existing:
                    if key:
                        transaction.on_commit(partial(content.delete, key))
                    return message_payload(existing, user)
            seq = _advance(thread)
            row = Message.objects.create(
                id=message_id,
                conversation=thread,
                sender=user,
                client_id=client_id,
                body=body,
                object_key=key,
                seq=seq,
                updated_seq=seq,
                moderation_status=status,
                moderation_engine=engine,
            )
            if status == "approved":
                _announce(row)
            return message_payload(row, user)
    except Exception:
        if key:
            content.delete(key)
        raise


def _locked_message(message_id: uuid.UUID) -> Message:
    thread = (
        Conversation.objects.select_for_update(of=("self",))
        .filter(messages__pk=message_id)
        .first()
    )
    if thread is None:
        raise missing()
    message = Message.objects.get(pk=message_id, conversation=thread)
    message.conversation = thread
    return message


@transaction.atomic
def remove(
    admin: User, message_id: uuid.UUID, reason: str, report_id: uuid.UUID | None = None
) -> dict[str, Any]:
    row = _locked_message(message_id)
    if row.deleted_at:
        raise ServiceError(
            "Message already deleted", 409, code=ErrorCode.MESSAGE_ALREADY_DELETED
        )
    report = resolve_for_decision(
        admin,
        report_id,
        resolution=ReportResolution.MESSAGE_DELETED,
        target_type=ReportTargetType.MESSAGE,
        target_id=row.pk,
    )
    if row.object_key:
        transaction.on_commit(partial(content.delete, row.object_key))
    row.body = row.object_key = ""
    row.deleted_at = timezone.now()
    row.deleted_by = admin
    row.updated_seq = _advance(row.conversation)
    row.save(
        update_fields=["body", "object_key", "deleted_at", "deleted_by", "updated_seq"]
    )
    ModerationAction.objects.create(
        admin=admin,
        report=report,
        action=ModerationActionType.MESSAGE_DELETED,
        target_type=ReportTargetType.MESSAGE,
        target_id=row.pk,
        reason=reason,
    )
    audit.record(
        action=AuditAction.MESSAGE_DELETED,
        actor=admin,
        object_type="message",
        object_id=row.pk,
        metadata={"report_id": str(report_id) if report_id else None},
    )
    assignment = row.conversation.assignment
    notify_many(
        recipients=[assignment.quest.quest_giver, assignment.adventurer],
        type=NotificationType.MESSAGE_REMOVED,
        payload={**_event(row), "updated_seq": row.updated_seq},
    )
    result: dict[str, Any] = {
        "message": {
            "id": str(row.pk),
            "deleted": True,
            "deleted_at": row.deleted_at.isoformat(),
            "seq": row.seq,
            "updated_seq": row.updated_seq,
        }
    }
    if report:
        result["report"] = {
            "id": str(report.pk),
            "status": report.status,
            "resolution": report.resolution,
            "resolved_by": str(admin.pk),
            "resolved_at": report.resolved_at.isoformat()
            if report.resolved_at
            else None,
        }
    return result


def pending_images():
    if not settings.CHAT_MODERATION_API_KEY:
        return Message.objects.none()
    return Message.objects.filter(
        moderation_status="pending", deleted_at=None
    ).order_by("created_at")[:50]


def review_pending() -> int:
    """Retry private images outside row locks, then publish the decision once."""
    reviewed = 0
    for candidate in pending_images():
        try:
            with evidence_storage().open(candidate.object_key, "rb") as photo:
                image = photo.read()
        except Exception:
            content.logger.warning("Could not read pending chat image")
            continue
        mime = "image/" + candidate.object_key.rsplit(".", 1)[-1].replace("jpg", "jpeg")
        decision = content.flagged(candidate.body, image, mime)
        if decision is None:
            continue
        with transaction.atomic():
            row = _locked_message(candidate.pk)
            if row.deleted_at or row.moderation_status != "pending":
                continue
            row.moderation_status = "rejected" if decision else "approved"
            row.moderation_engine = "openai_moderation"
            row.updated_seq = _advance(row.conversation)
            if decision:
                transaction.on_commit(partial(content.delete, row.object_key))
                row.object_key = row.body = ""
            row.save(
                update_fields=[
                    "moderation_status",
                    "moderation_engine",
                    "updated_seq",
                    "object_key",
                    "body",
                ]
            )
            if not decision:
                _announce(row)
            reviewed += 1
    return reviewed
