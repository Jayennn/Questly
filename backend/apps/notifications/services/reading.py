"""Reading and marking notifications.

The listing is a cursor listing (contract §3.7, §3.10.1) with one addition the
contract names for this endpoint: `after_seq`, a polling watermark. The two are
different tools and a client uses one or the other — `cursor` to scroll a list
that is changing under it, `after_seq` to ask "what is newer than what I have
rendered". Both are accepted together; both are applied.

## The cursor

A cursor is a signed payload carrying the last row's `seq` and a fingerprint of
the filter set. It is opaque: `django.core.signing` produces a base64 string and
verifies the signature on the way back, so a tampered cursor is refused rather
than honoured, and one older than `CURSOR_TTL_HOURS` is refused rather than
paging from a position whose rows may have been deleted.

The fingerprint is what makes a cursor from "all notifications" invalid for
"unread only": honouring it would page a different list from a position that
belongs to the first one, silently skipping rows.
"""

import hashlib
import uuid
from collections.abc import Mapping
from typing import Any

from django.conf import settings
from django.core import signing
from django.db.models import Max, QuerySet
from django.utils import timezone

from apps.notifications.enums import NotificationType
from apps.notifications.models import Notification
from apps.notifications.serializers import notification_payload
from apps.users.models import User
from config.errors import ErrorCode, ServiceError

DEFAULT_LIMIT = 20
MAX_LIMIT = 100

# Domain separation: a signature minted for a cursor must not verify anywhere
# else, even if another feature later signs a similar payload.
CURSOR_SALT = "notifications.cursor"

TRUE_VALUES = {"true", "1", "yes", "on"}
FALSE_VALUES = {"false", "0", "no", "off"}


def _invalid(message: str, details: Mapping[str, Any] | None = None) -> ServiceError:
    return ServiceError(
        message,
        400,
        dict(details or {}),
        code=ErrorCode.VALIDATION_ERROR,
    )


def _parse_bool(params: Mapping[str, Any], name: str, default: bool) -> bool:
    raw = params.get(name)
    if raw in (None, ""):
        return default
    value = str(raw).strip().lower()
    if value in TRUE_VALUES:
        return True
    if value in FALSE_VALUES:
        return False
    raise _invalid(f"{name} must be a boolean", {name: ["must be true or false"]})


def _read_int(params: Mapping[str, Any], name: str, *, minimum: int) -> int | None:
    """One integer query parameter, or `None` when it was not supplied."""
    raw = params.get(name)
    if raw in (None, ""):
        return None
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError) as exc:
        raise _invalid(
            f"{name} must be an integer", {name: ["must be an integer"]}
        ) from exc
    if value < minimum:
        raise _invalid(
            f"{name} must be at least {minimum}",
            {name: [f"must be at least {minimum}"]},
        )
    return value


def _parse_limit(params: Mapping[str, Any]) -> int:
    value = _read_int(params, "limit", minimum=1)
    if value is None:
        return DEFAULT_LIMIT
    # Clamped, not refused: §3.7 makes an oversized page size a clamp, and a
    # limit is the same kind of preference.
    return min(value, MAX_LIMIT)


def _parse_types(params: Mapping[str, Any]) -> tuple[str, ...]:
    raw = params.get("type")
    if raw in (None, ""):
        return ()
    values = [part.strip().lower() for part in str(raw).split(",") if part.strip()]
    unknown = [value for value in values if value not in NotificationType.values]
    if unknown:
        raise _invalid(
            "Invalid notification type filter",
            {"type": [f"unknown: {', '.join(sorted(unknown))}"]},
        )
    # Sorted and de-duplicated so the cursor fingerprint of `a,b` equals `b,a`.
    return tuple(sorted(set(values)))


def _fingerprint(unread_only: bool, types: tuple[str, ...]) -> str:
    material = f"{int(unread_only)}:{','.join(types)}"
    return hashlib.sha256(material.encode()).hexdigest()[:16]


def _encode_cursor(*, last_seq: int, unread_only: bool, types: tuple[str, ...]) -> str:
    return signing.dumps(
        {"s": last_seq, "f": _fingerprint(unread_only, types)},
        salt=CURSOR_SALT,
        compress=True,
    )


def _decode_cursor(
    cursor: str,
    *,
    unread_only: bool,
    types: tuple[str, ...],
) -> int:
    try:
        payload = signing.loads(
            cursor,
            salt=CURSOR_SALT,
            max_age=settings.CURSOR_TTL_HOURS * 3600,
        )
    except signing.SignatureExpired as exc:
        raise ServiceError(
            "Cursor expired",
            400,
            code=ErrorCode.INVALID_CURSOR,
        ) from exc
    except signing.BadSignature as exc:
        raise ServiceError(
            "Cursor is not valid",
            400,
            code=ErrorCode.INVALID_CURSOR,
        ) from exc

    if not isinstance(payload, dict):
        raise ServiceError("Cursor is not valid", 400, code=ErrorCode.INVALID_CURSOR)

    last_seq = payload.get("s")
    if not isinstance(last_seq, int) or last_seq < 0:
        raise ServiceError("Cursor is not valid", 400, code=ErrorCode.INVALID_CURSOR)

    if payload.get("f") != _fingerprint(unread_only, types):
        raise ServiceError(
            "Cursor belongs to a different filter set",
            400,
            code=ErrorCode.CURSOR_FILTER_MISMATCH,
        )

    return last_seq


def unread_count(user: User) -> int:
    """How many of this account's notifications are unread.

    Deliberately independent of the listing's filters: the badge answers "is
    there anything I have not seen", and a type filter is a way of reading the
    list, not a claim about the badge.
    """
    return Notification.objects.filter(recipient=user, read_at__isnull=True).count()


def latest_seq(user: User) -> int:
    """The highest `seq` this account has been given, or 0.

    A watermark, so it is the whole inbox's maximum and not the filtered page's:
    a client that has rendered everything up to `latest_seq` has missed nothing,
    whatever filter it happened to be looking at.
    """
    value = Notification.objects.filter(recipient=user).aggregate(top=Max("seq"))["top"]
    return int(value or 0)


def list_notifications(user: User, params: Mapping[str, Any]) -> dict[str, Any]:
    """E-47: one page of the caller's inbox, newest first by `seq`."""
    unread_only = _parse_bool(params, "unread_only", False)
    types = _parse_types(params)
    limit = _parse_limit(params)
    after_seq = _read_int(params, "after_seq", minimum=0)

    queryset: QuerySet[Notification] = Notification.objects.filter(recipient=user)

    if unread_only:
        queryset = queryset.filter(read_at__isnull=True)
    if types:
        queryset = queryset.filter(type__in=types)
    if after_seq is not None:
        queryset = queryset.filter(seq__gt=after_seq)

    cursor = params.get("cursor")
    if cursor not in (None, ""):
        last_seq = _decode_cursor(str(cursor), unread_only=unread_only, types=types)
        queryset = queryset.filter(seq__lt=last_seq)

    # One extra row answers `has_more` without a second query and without a
    # count over a table that grows forever.
    rows = list(queryset.order_by("-seq")[: limit + 1])
    has_more = len(rows) > limit
    page = rows[:limit]

    next_cursor = (
        _encode_cursor(last_seq=page[-1].seq, unread_only=unread_only, types=types)
        if has_more and page
        else None
    )

    return {
        "results": [notification_payload(row) for row in page],
        "next_cursor": next_cursor,
        "has_more": has_more,
        "latest_seq": latest_seq(user),
        "unread_count": unread_count(user),
    }


def mark_read(user: User, notification_id: uuid.UUID) -> dict[str, Any]:
    """E-48: mark one notification read.

    Another account's notification answers 404, not 403: whether it exists is not
    something a stranger should learn (contract §16.4). Idempotent — a second call
    returns the original timestamp rather than moving it, because "when did I read
    this" is a fact, not a last-touch time.
    """
    notification = Notification.objects.filter(
        id=notification_id, recipient=user
    ).first()
    if notification is None:
        raise ServiceError(
            "Notification not found", 404, code=ErrorCode.RESOURCE_NOT_FOUND
        )

    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])

    return {
        "id": str(notification.id),
        "read_at": notification.read_at.isoformat(),
        "unread_count": unread_count(user),
    }


def mark_all_read(user: User) -> dict[str, Any]:
    """E-49: clear the badge, reporting how many rows that cleared."""
    marked = Notification.objects.filter(recipient=user, read_at__isnull=True).update(
        read_at=timezone.now()
    )

    return {"marked_read": marked, "unread_count": unread_count(user)}
