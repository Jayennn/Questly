"""The notification service surface.

`notify` is what domain services import; the rest is what the endpoints call.
Kept behind one module so an emitter writes
`from apps.notifications.services import notify` and nothing else.
"""

from .devices import register as register_device
from .devices import remove as remove_device
from .emitting import notify, notify_many
from .reading import list_notifications, mark_all_read, mark_read, unread_count

__all__ = [
    "list_notifications",
    "mark_all_read",
    "mark_read",
    "notify",
    "notify_many",
    "register_device",
    "remove_device",
    "unread_count",
]
