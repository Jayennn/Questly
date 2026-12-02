"""Fixtures shared by the notification tests."""

import json
from typing import Any, cast

from django.http import HttpResponse
from rest_framework.test import APIClient

from apps.notifications.enums import NotificationType
from apps.notifications.models import Notification
from apps.users.models import User
from config.testing import ThrottleIsolatedTestCase


def make_notification(
    recipient: User,
    *,
    type: str = NotificationType.NEW_RATING,
    payload: dict[str, Any] | None = None,
    read: bool = False,
) -> Notification:
    """One row, written directly.

    The listing and read tests are about the API over stored rows, not about the
    emitters — those have their own file. Writing the row directly keeps a
    pagination test from having to publish a quest to get three rows.
    """
    from django.utils import timezone

    notification = Notification.objects.create(
        recipient=recipient,
        type=type,
        payload=payload if payload is not None else {},
    )
    if read:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])
    return notification


class NotificationApiMixin(ThrottleIsolatedTestCase):
    """A typed client for the notification endpoints.

    rest_framework ships no type stubs, so the client methods are cast; the
    pattern is `apps.quests.tests.helpers`.
    """

    api: APIClient

    def setUp(self) -> None:
        self.api = APIClient()

    def get(self, path: str) -> HttpResponse:
        return cast(HttpResponse, self.api.get(path))

    def post(self, path: str, data: dict[str, Any] | None = None) -> HttpResponse:
        return cast(HttpResponse, self.api.post(path, data or {}, format="json"))

    def delete(self, path: str) -> HttpResponse:
        return cast(HttpResponse, self.api.delete(path))

    def body(self, response: HttpResponse) -> dict[str, Any]:
        return cast(dict[str, Any], json.loads(response.content))

    def data(self, response: HttpResponse) -> Any:
        return self.body(response)["data"]

    def authenticate(self, user: User) -> None:
        self.api.force_authenticate(user)
