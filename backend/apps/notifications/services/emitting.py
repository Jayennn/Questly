"""Writing notifications, and dispatching the push that follows one.

Three rules, each of which is a failure mode this module exists to prevent:

1. **A notification never breaks its caller.** `notify` catches everything. The
   quest was published, the money moved, the rating was stored — a row that
   failed to insert must not turn a completed action into a 500.
2. **A rolled-back transaction leaves no notification.** The row is inserted in
   the caller's transaction, so a rollback removes it with everything else. This
   is not a feature added here; it is a consequence of not writing outside the
   transaction, which is why nothing in this module opens one.
3. **A push only fires for a committed row.** Dispatch is scheduled with
   `transaction.on_commit`, so a notification for a transition that later rolled
   back is never sent to a phone.

The recipient is always a `User` the caller already holds. There is no endpoint
that creates a notification (contract §16.2) — the emitters are domain services.
"""

import logging
from collections.abc import Iterable, Mapping
from typing import Any

from django.db import transaction

from apps.notifications.models import Notification, PushDevice
from apps.notifications.services.push import get_dispatcher
from apps.users.models import User

logger = logging.getLogger(__name__)

# The payload is a small object of ids and display strings (contract §16.1).
# This bound is a backstop against a caller passing a whole object; the emitters
# are the real gate, and they pass identifiers only.
MAX_PAYLOAD_KEYS = 12
MAX_PAYLOAD_VALUE_LENGTH = 200


def _clean_payload(payload: Mapping[str, Any] | None) -> dict[str, Any]:
    """Keep JSON primitives, drop nulls, and refuse anything oversized.

    Dropping nulls is deliberate: the contract says a field is present and may be
    null, but a payload is a lookup table for a deep link, and a null there is a
    key with nothing to resolve. Omitting it is the same fact with less noise.
    """
    cleaned: dict[str, Any] = {}
    for key, value in list((payload or {}).items())[:MAX_PAYLOAD_KEYS]:
        if value is None:
            continue
        if isinstance(value, str):
            cleaned[key] = value[:MAX_PAYLOAD_VALUE_LENGTH]
        elif isinstance(value, bool | int | float):
            cleaned[key] = value
        else:
            # An id that arrives as a UUID is the common case; `str` is the only
            # representation JSON can carry.
            cleaned[key] = str(value)[:MAX_PAYLOAD_VALUE_LENGTH]
    return cleaned


def notify(
    *,
    recipient: User | None,
    type: str,
    payload: Mapping[str, Any] | None = None,
) -> Notification | None:
    """Record one notification for one recipient.

    Returns the row, or `None` when there is nothing to write or the write
    failed. Callers ignore the return value: a notification is a side effect,
    never a result a request reports.
    """
    if recipient is None:
        return None

    try:
        notification = Notification.objects.create(
            recipient=recipient,
            type=type,
            payload=_clean_payload(payload),
        )
    except Exception:
        # Broad on purpose: this is the "a notification must not break the
        # domain" boundary. The exception is logged with its traceback so the
        # defect is visible, and the caller carries on with its own result.
        logger.exception(
            "Could not record a %s notification for user %s", type, recipient.pk
        )
        return None

    _schedule_push(notification)
    return notification


def notify_many(
    *,
    recipients: Iterable[User],
    type: str,
    payload: Mapping[str, Any] | None = None,
) -> list[Notification]:
    """`notify` for each recipient, de-duplicated by id.

    The same person can be reached twice by one transition — a Quest Giver who
    also applied to their own quest is impossible, but a bulk close can name a
    user twice through two rows. One notification per person is the rule.
    """
    seen: set[Any] = set()
    written: list[Notification] = []
    for recipient in recipients:
        if recipient.pk in seen:
            continue
        seen.add(recipient.pk)
        notification = notify(recipient=recipient, type=type, payload=payload)
        if notification is not None:
            written.append(notification)
    return written


def _schedule_push(notification: Notification) -> None:
    """Dispatch after the caller's transaction commits, if it ever does.

    Outside an atomic block `on_commit` runs immediately, which is correct: there
    is nothing to wait for. Inside one it runs on commit, and never on rollback.
    """
    try:
        transaction.on_commit(lambda: _dispatch(notification))
    except Exception:
        # Scheduling itself should not fail, but if it does the row is already
        # written and the in-app list is still correct.
        logger.exception(
            "Could not schedule a push for notification %s", notification.id
        )


def _dispatch(notification: Notification) -> None:
    """Best-effort push. Never raises.

    The device list is read here rather than captured at emit time: a device
    registered between the row and the commit is a device that should receive
    it, and a token removed in that window is one that should not.
    """
    try:
        # Raw column: pyright's django-stubs does not model `<fk>_id`.
        recipient_id = notification.recipient_id  # type: ignore[attr-defined]
        tokens = list(
            PushDevice.objects.filter(user_id=recipient_id).values_list(
                "expo_push_token", flat=True
            )
        )
        if not tokens:
            return
        get_dispatcher().dispatch(tokens=tokens, notification=notification)
    except Exception:
        # A push failure is not the request's failure (contract §16.2). The row
        # is the durable record; this is the optimisation that may be missed.
        logger.exception("Push dispatch failed for notification %s", notification.id)
