"""Registering and forgetting a push device.

The token is the identity, not the row: a phone that changes hands must stop
receiving the previous owner's notifications, so registration **reassigns** an
existing token to the caller rather than inserting a second row (contract
§16.6). Two rows for one token would make the delivery path pick one arbitrarily
and deliver one account's notifications to another.

Deletion is owner-scoped and answers 404 for a token that belongs to somebody
else, for the same reason a notification does: whether this device exists is not
something a stranger should learn.
"""

import re
from collections.abc import Mapping
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.notifications.enums import PushPlatform
from apps.notifications.models import PushDevice
from apps.users.models import User
from config.errors import ErrorCode, ServiceError

# Expo's documented token forms. Both prefixes are in use depending on the SDK
# that minted the token, so both are accepted.
TOKEN_PATTERN = re.compile(
    r"^(?:ExponentPushToken|ExpoPushToken)\[[A-Za-z0-9_\-]{10,64}\]$"
)

MAX_TOKEN_LENGTH = 128


def _validate_token(raw: Any) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ServiceError(
            "Device registration invalid",
            400,
            {"expo_push_token": ["is required"]},
            code=ErrorCode.VALIDATION_ERROR,
        )
    token = raw.strip()
    if len(token) > MAX_TOKEN_LENGTH or not TOKEN_PATTERN.match(token):
        raise ServiceError(
            "Device registration invalid",
            400,
            {"expo_push_token": ["must be an Expo push token"]},
            code=ErrorCode.VALIDATION_ERROR,
        )
    return token


def _validate_platform(raw: Any) -> str:
    if raw not in PushPlatform.values:
        raise ServiceError(
            "Device registration invalid",
            400,
            {"platform": [f"must be one of {sorted(PushPlatform.values)}"]},
            code=ErrorCode.VALIDATION_ERROR,
        )
    return str(raw)


def register(user: User, data: Mapping[str, Any]) -> PushDevice:
    """E-50: create the device, or take it over and refresh `last_seen_at`."""
    token = _validate_token(data.get("expo_push_token"))
    platform = _validate_platform(data.get("platform"))

    with transaction.atomic():
        device = (
            PushDevice.objects.select_for_update().filter(expo_push_token=token).first()
        )

        if device is None:
            return PushDevice.objects.create(
                user=user,
                expo_push_token=token,
                platform=platform,
                last_seen_at=timezone.now(),
            )

        # The same token, possibly a different account. Reassigning is the only
        # correct answer: the device is the thing that receives, and it belongs
        # to whoever is signed in on it now.
        device.user = user
        device.platform = platform
        device.last_seen_at = timezone.now()
        device.save(update_fields=["user", "platform", "last_seen_at"])
        return device


def remove(user: User, token: str) -> None:
    """E-51: forget the caller's device.

    A token that belongs to somebody else is a 404, not a 403 — the same rule as
    reading a notification.
    """
    deleted, _ = PushDevice.objects.filter(
        user=user, expo_push_token=token.strip()
    ).delete()
    if not deleted:
        raise ServiceError("Device not found", 404, code=ErrorCode.RESOURCE_NOT_FOUND)
