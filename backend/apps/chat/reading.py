import uuid
from typing import Any

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from apps.users.enums import AccountStatus
from apps.users.models import User
from config.errors import ErrorCode, ServiceError

from .access import WRITABLE, locked_chat, quest_for
from .models import Conversation, Message
from .serializers import message_payload, participant

SALT = "chat.cursor"


def _position(cursor: str, scope: list) -> tuple[int, int]:
    try:
        data = signing.loads(
            cursor, salt=SALT, max_age=settings.CURSOR_TTL_HOURS * 3600
        )
    except signing.BadSignature as exc:
        raise ServiceError(
            "Invalid cursor", 400, code=ErrorCode.INVALID_CURSOR
        ) from exc
    if data["scope"] != scope:
        raise ServiceError(
            "Cursor belongs to a different chat or filter",
            400,
            code=ErrorCode.CURSOR_FILTER_MISMATCH,
        )
    return data["position"], data["through"]


def _mark_read(thread: Conversation, user: User, page: list[Message]) -> None:
    changed = []
    now = timezone.now()
    for message in page:
        if (
            message.sender.pk != user.pk
            and not message.read_at
            and not message.deleted_at
            and message.moderation_status == "approved"
        ):
            thread.latest_seq += 1
            message.updated_seq = thread.latest_seq
            message.read_at = now
            changed.append(message)
    if changed:
        Message.objects.bulk_update(changed, ["updated_seq", "read_at"])
        thread.save(update_fields=["latest_seq"])


@transaction.atomic
def read_chat(
    user: User, quest_id: uuid.UUID, params: dict[str, Any]
) -> dict[str, Any]:
    quest = quest_for(quest_id, lock=True)
    thread = locked_chat(
        quest,
        user,
        conversation_id=params.get("conversation_id"),
        assignment_id=params.get("assignment_id"),
    )
    limit = min(params["limit"], 100)
    since = params.get("since")
    after = params.get("after_seq")
    polling = after is not None
    scope = [str(thread.pk), str(user.pk), after, since.isoformat() if since else None]
    cursor = params.get("cursor")
    position, through = (
        _position(cursor, scope) if cursor else (None, thread.latest_seq)
    )
    rows = Message.objects.filter(conversation=thread).select_related("sender")
    if since:
        rows = rows.filter(created_at__gte=since)
    if polling:
        rows = rows.filter(
            updated_seq__gt=position if position is not None else after,
            updated_seq__lte=through,
        ).order_by("updated_seq")
        if (
            not cursor
            and rows[
                settings.POLL_BACKFILL_MAX_ROWS : settings.POLL_BACKFILL_MAX_ROWS + 1
            ].exists()
        ):
            raise ServiceError(
                "Refresh this chat", 400, code=ErrorCode.POLL_CURSOR_TOO_OLD
            )
    else:
        if position is not None:
            rows = rows.filter(seq__lt=position)
        rows = rows.order_by("-seq")

    page = list(rows[: limit + 1])
    more = len(page) > limit
    page = page[:limit]
    next_cursor = None
    if more:
        last = page[-1].updated_seq if polling else page[-1].seq
        next_cursor = signing.dumps(
            {"scope": scope, "position": last, "through": through}, salt=SALT
        )
    if not polling:
        page.reverse()
    for row in page:
        row.conversation = thread
    if params["mark_read"]:
        _mark_read(thread, user, page)
    runner = thread.assignment.adventurer
    other = runner if quest.quest_giver.pk == user.pk else quest.quest_giver
    return {
        "conversation": {
            "id": str(thread.pk),
            "quest_id": str(quest.pk),
            "assignment_id": str(thread.assignment.pk),
            "created_at": thread.created_at.isoformat(),
            "closed_at": thread.closed_at.isoformat() if thread.closed_at else None,
            "is_read_only": bool(thread.closed_at)
            or quest.status not in WRITABLE
            or user.account_status != AccountStatus.ACTIVE,
            "other_participant": participant(other),
            "quest_title": quest.title,
            "my_role": "quest_giver"
            if user.pk == quest.quest_giver.pk
            else "adventurer",
        },
        "results": [message_payload(row, user) for row in page],
        "latest_seq": through if polling and (more or cursor) else thread.latest_seq,
        "next_cursor": next_cursor,
        "has_more": more,
    }


def history(user: User, quest_id: uuid.UUID) -> dict[str, Any]:
    quest = quest_for(quest_id)
    if quest.quest_giver.pk != user.pk:
        raise ServiceError(
            "Only the giver can view past assignments",
            403,
            code=ErrorCode.FORBIDDEN_RESOURCE,
        )
    threads = (
        Conversation.objects.filter(assignment__quest=quest, closed_at__isnull=False)
        .select_related("assignment__adventurer")
        .annotate(total=Count("messages"))
        .order_by("-closed_at", "id")
    )
    return {
        "results": [
            {
                "conversation_id": str(thread.pk),
                "assignment_id": str(thread.assignment.pk),
                "adventurer": participant(thread.assignment.adventurer),
                "closed_at": thread.closed_at.isoformat() if thread.closed_at else None,
                "assignment_outcome": thread.assignment_outcome,
                "message_count": thread.total,
                "read_only": True,
            }
            for thread in threads
        ]
    }
