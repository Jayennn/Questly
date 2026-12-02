"""E-48 and E-49: marking one read, marking all read, and who may do it."""

import uuid

from django.http import HttpResponse

from apps.notifications.models import Notification
from apps.notifications.tests.helpers import NotificationApiMixin, make_notification
from apps.quests.tests.helpers import make_user


class MarkReadTests(NotificationApiMixin):
    def setUp(self) -> None:
        super().setUp()
        self.user = make_user()
        self.authenticate(self.user)

    def read(self, notification_id: uuid.UUID) -> HttpResponse:
        return self.post(f"/api/v1/notifications/{notification_id}/read/")

    def test_marking_read_sets_the_timestamp_and_decrements_the_badge(self) -> None:
        notification = make_notification(self.user)
        make_notification(self.user)

        response = self.read(notification.id)

        self.assertEqual(response.status_code, 200)
        data = self.data(response)
        self.assertEqual(data["id"], str(notification.id))
        self.assertIsNotNone(data["read_at"])
        self.assertEqual(data["unread_count"], 1)

        notification.refresh_from_db()
        self.assertIsNotNone(notification.read_at)

    def test_a_second_call_is_idempotent_and_keeps_the_original_time(self) -> None:
        notification = make_notification(self.user)

        first = self.data(self.read(notification.id))
        second = self.data(self.read(notification.id))

        self.assertEqual(first["read_at"], second["read_at"])
        self.assertEqual(second["unread_count"], 0)

    def test_another_accounts_notification_is_indistinguishable_from_missing(
        self,
    ) -> None:
        stranger = make_user()
        theirs = make_notification(stranger)

        response = self.read(theirs.id)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.body(response)["error"]["code"], "RESOURCE_NOT_FOUND")
        theirs.refresh_from_db()
        self.assertIsNone(theirs.read_at)

    def test_an_unknown_id_is_404(self) -> None:
        response = self.read(uuid.uuid4())

        self.assertEqual(response.status_code, 404)

    def test_unauthenticated_is_401(self) -> None:
        notification = make_notification(self.user)
        self.api.force_authenticate(None)

        self.assertEqual(self.read(notification.id).status_code, 401)


class MarkAllReadTests(NotificationApiMixin):
    def setUp(self) -> None:
        super().setUp()
        self.user = make_user()
        self.authenticate(self.user)

    def read_all(self) -> HttpResponse:
        return self.post("/api/v1/notifications/read-all/")

    def test_it_clears_every_unread_row_and_reports_the_count(self) -> None:
        make_notification(self.user)
        make_notification(self.user)
        make_notification(self.user, read=True)

        response = self.read_all()

        self.assertEqual(response.status_code, 200)
        data = self.data(response)
        self.assertEqual(data["marked_read"], 2)
        self.assertEqual(data["unread_count"], 0)
        self.assertEqual(
            Notification.objects.filter(
                recipient=self.user, read_at__isnull=True
            ).count(),
            0,
        )

    def test_a_second_call_marks_nothing(self) -> None:
        make_notification(self.user)
        self.read_all()

        data = self.data(self.read_all())

        self.assertEqual(data["marked_read"], 0)
        self.assertEqual(data["unread_count"], 0)

    def test_it_does_not_touch_another_accounts_rows(self) -> None:
        stranger = make_user()
        theirs = make_notification(stranger)
        make_notification(self.user)

        self.read_all()

        theirs.refresh_from_db()
        self.assertIsNone(theirs.read_at)

    def test_unauthenticated_is_401(self) -> None:
        self.api.force_authenticate(None)

        self.assertEqual(self.read_all().status_code, 401)
