"""The push-delivery seam.

There is no Expo credential in this build, and a network call in a test or a
local run would be a call nobody asked for. So the seam is explicit, the same
way `EvidenceModerator` is (`apps/quests/services/moderation.py`):

- `PushDispatcher` is the interface. A real provider implements one method.
- `LocalDispatcher` is what ships: it records what *would* have been sent, at
  DEBUG, and returns. No network, no key, no failure mode.
- `get_dispatcher()` resolves `settings.PUSH_DISPATCHER`, so a deployment swaps
  the implementation by setting one environment variable.

What this build therefore guarantees is the in-app half: the `NOTIFICATION` row
is written and readable, which is the authoritative record. The push is an
optimisation on top of it (contract §16.2), and today that optimisation is a log
line.
"""

import logging
from collections.abc import Sequence
from typing import Protocol

from django.conf import settings
from django.utils.module_loading import import_string

from apps.notifications.models import Notification

logger = logging.getLogger(__name__)


class PushDispatcher(Protocol):
    """The interface a real provider implements.

    One synchronous call per notification. It receives the tokens rather than
    fetching them, so the dispatcher has no opinion about which devices exist —
    that is `emitting._dispatch`, which reads `PUSH_DEVICE` inside the request
    that produced the notification.
    """

    def dispatch(self, *, tokens: Sequence[str], notification: Notification) -> None:
        """Deliver one notification to every token, or fail quietly."""
        ...


class LocalDispatcher:
    """The implementation that ships: no network.

    It logs at DEBUG rather than INFO because a local run produces these on
    every quest action, and a line per notification at INFO would be noise. What
    it records is the fact and the count — never the payload, which can name a
    quest but must never be widened into a place to log PII.
    """

    def dispatch(self, *, tokens: Sequence[str], notification: Notification) -> None:
        logger.debug(
            "push (local): %s notification %s to %d device(s)",
            notification.type,
            notification.id,
            len(tokens),
        )


def get_dispatcher() -> PushDispatcher:
    """The configured dispatcher.

    Resolved per call, so `override_settings` in a test takes effect and a
    deployment's setting is read once per notification rather than once per
    process.
    """
    return import_string(settings.PUSH_DISPATCHER)()  # type: ignore[no-any-return]
