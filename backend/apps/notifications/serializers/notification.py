"""The shapes these endpoints return.

Small and hand-built rather than a `ModelSerializer`, for the reason the rest of
the API is: the response is a contract, and a serializer that follows the model
would start returning a new column the day one is added.
"""

from typing import Any

from apps.notifications.models import Notification, PushDevice


def notification_payload(notification: Notification) -> dict[str, Any]:
    """One notification, as E-47 and E-48 return it."""
    return {
        "id": str(notification.id),
        "seq": notification.seq,
        "type": notification.type,
        "payload": notification.payload,
        "read_at": (
            notification.read_at.isoformat()
            if notification.read_at is not None
            else None
        ),
        "created_at": notification.created_at.isoformat(),
    }


def device_payload(device: PushDevice) -> dict[str, Any]:
    """One registered device, as E-50 returns it.

    The token is echoed: the client already knows it, and it is what E-51's path
    needs. It is not a secret — it is an address Expo delivers to — but it is
    also never logged.
    """
    return {
        "id": str(device.id),
        "expo_push_token": device.expo_push_token,
        "platform": device.platform,
        "last_seen_at": device.last_seen_at.isoformat(),
    }
