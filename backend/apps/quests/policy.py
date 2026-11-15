"""The quest rules that come from configuration rather than from a request.

Both functions here are pure reads of settings, and they live outside the service
layer because two layers need the same answer and neither may import the other:
`services.lifecycle` decides whether to write a confirmation deadline, and
`serializers.quest` reports the deadline it wrote. A serializer importing the
lifecycle service pulls in `services.__init__`, which imports `publishing`, which
imports the serializers — a cycle. This module imports nothing but settings, so
both can depend on it.

They are functions rather than constants because the value is read at call time:
a test flips `AUTO_RELEASE_ENABLED` and the command and the API must both answer
from the place they read it.
"""

from datetime import timedelta

from django.conf import settings


def auto_release_enabled() -> bool:
    """Whether the sweep is allowed to pay out at all.

    Read at call time so a test can flip it, and so the command and the API
    answer from the same place.
    """
    return bool(settings.AUTO_RELEASE_ENABLED)


def auto_release_window() -> timedelta:
    """How long a completed quest waits for the Quest Giver's confirmation."""
    return timedelta(hours=settings.AUTO_RELEASE_HOURS)
