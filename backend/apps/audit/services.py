"""Writing and reading the audit log.

Two rules:

- **Append-only.** `record` is the only write, and nothing updates or deletes a
  row. A log that can be edited records what someone last decided it should say.
- **The reader filters, it never infers.** Every action an endpoint writes is a
  legal `action` filter value, so an Admin cannot be shown a list that omits
  events which exist.
"""

import uuid
from collections.abc import Mapping
from typing import Any, cast

from django.db.models import QuerySet

from apps.audit.models import AuditAction, AuditLog
from apps.users.models import User
from config.errors import ErrorCode, ServiceError

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


def record(
    *,
    action: str,
    object_type: str,
    object_id: uuid.UUID | None = None,
    actor: User | None = None,
    metadata: Mapping[str, Any] | None = None,
    actor_label: str = "",
) -> AuditLog:
    """Append one entry.

    `actor_label` is used when there is no human actor — a sweep or a gateway
    callback — so "who did this" is never blank. When both are supplied the label
    is kept as a note and the FK as the authority.
    """
    return AuditLog.objects.create(
        action=action,
        object_type=object_type,
        object_id=object_id,
        actor=actor,
        actor_label=actor_label[:64],
        metadata=dict(metadata or {}),
    )


def _valid(value: Any, allowed: Any, field: str) -> str | None:
    if value in (None, ""):
        return None
    text = str(value)
    if text not in allowed:
        raise ServiceError(
            "Invalid filter",
            400,
            {field: [f"must be one of {sorted(allowed)}"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )
    return text


def read(params: Mapping[str, Any]) -> dict[str, Any]:
    """E-61: the log, newest first, page-numbered.

    Page numbers rather than a cursor because this is an operator's tool, not a
    feed: an Admin looking for one event wants to jump to a page, and the log is
    append-only so the offsets stay meaningful.
    """
    queryset: QuerySet[AuditLog] = AuditLog.objects.select_related("actor")

    action = _valid(params.get("action"), AuditAction.values, "action")
    if action is not None:
        queryset = queryset.filter(action=action)

    object_type = _valid(params.get("object_type"), OBJECT_TYPES, "object_type")
    if object_type is not None:
        queryset = queryset.filter(object_type=object_type)

    raw_object_id = params.get("object_id")
    if raw_object_id not in (None, ""):
        try:
            queryset = queryset.filter(object_id=uuid.UUID(str(raw_object_id)))
        except ValueError as exc:
            raise ServiceError(
                "Invalid filter",
                400,
                {"object_id": ["must be a UUID"]},
                code=ErrorCode.INVALID_QUERY_PARAMETERS,
            ) from exc

    raw_actor = params.get("actor_id")
    if raw_actor not in (None, ""):
        try:
            queryset = queryset.filter(actor_id=uuid.UUID(str(raw_actor)))
        except ValueError as exc:
            raise ServiceError(
                "Invalid filter",
                400,
                {"actor_id": ["must be a UUID"]},
                code=ErrorCode.INVALID_QUERY_PARAMETERS,
            ) from exc

    page = _positive(params.get("page"), 1)
    page_size = min(
        _positive(params.get("page_size"), DEFAULT_PAGE_SIZE), MAX_PAGE_SIZE
    )
    total = queryset.count()
    rows = list(queryset[(page - 1) * page_size : page * page_size])

    return {
        "count": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
        "results": [
            {
                "id": str(row.id),
                "actor": (
                    {"id": str(row.actor.id), "username": row.actor.username}
                    if row.actor is not None
                    else {"id": None, "username": row.actor_label or "system"}
                ),
                "action": row.action,
                "object_type": row.object_type,
                "object_id": str(row.object_id) if row.object_id else None,
                "metadata": row.metadata,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ],
    }


def _positive(raw: Any, default: int) -> int:
    if raw in (None, ""):
        return default
    try:
        value = int(cast(str, raw))
    except (TypeError, ValueError) as exc:
        raise ServiceError(
            "Invalid pagination",
            400,
            {"page": ["must be an integer"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        ) from exc
    if value < 1:
        raise ServiceError(
            "Invalid pagination",
            400,
            {"page": ["must be at least 1"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )
    return value


# The object types an entry may name. A closed list for the same reason the
# actions are: a filter value that matches nothing because the writer spelled the
# type differently is a query that silently lies.
OBJECT_TYPES = frozenset(
    {
        "quest",
        "user",
        "user_verification",
        "report",
        "payment_transaction",
        "withdrawal",
        "ledger_transaction",
        "message",
    }
)
