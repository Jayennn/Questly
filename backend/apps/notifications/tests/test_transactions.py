"""The two safety properties a notification side effect must have.

1. **A notification never breaks its caller.** A domain action whose notification
   write fails still succeeds — the quest was published, the money moved, and a
   row that could not be inserted is a monitoring problem, not the user's.
2. **A rolled-back transition leaves no notification.** The row is written inside
   the caller's transaction, so a rollback takes it with everything else; and the
   push is scheduled with `transaction.on_commit`, so a phone is never told about
   something that did not happen.
"""

from collections.abc import Sequence
from unittest import mock

from django.db import transaction
from django.utils import timezone

from apps.notifications.enums import NotificationType
from apps.notifications.models import Notification, PushDevice
from apps.notifications.services import notify
from apps.quests.services import applications
from apps.quests.tests.helpers import make_quest, make_user
from config.testing import ThrottleIsolatedTestCase


class RecordingDispatcher:
    """A dispatcher that remembers instead of dialling out."""

    calls: list[tuple[tuple[str, ...], str]] = []

    def dispatch(self, *, tokens: Sequence[str], notification: Notification) -> None:
        RecordingDispatcher.calls.append((tuple(tokens), notification.type))


class BrokenDispatcher:
    """A dispatcher that fails, to prove the failure is contained."""

    def dispatch(self, *, tokens: Sequence[str], notification: Notification) -> None:
        raise RuntimeError("push provider is down")


class NotificationSafetyTests(ThrottleIsolatedTestCase):
    def setUp(self) -> None:
        RecordingDispatcher.calls = []

    def test_a_failed_insert_does_not_fail_the_caller(self) -> None:
        user = make_user()

        with mock.patch(
            "apps.notifications.models.Notification.objects.create",
            side_effect=RuntimeError("database is unhappy"),
        ):
            result = notify(recipient=user, type=NotificationType.NEW_RATING)

        self.assertIsNone(result)
        self.assertEqual(Notification.objects.filter(recipient=user).count(), 0)

    def test_a_rolled_back_transaction_leaves_no_notification(self) -> None:
        giver = make_user()
        applicant = make_user()
        quest = make_quest(giver)

        class Boom(Exception):
            pass

        with self.assertRaises(Boom), transaction.atomic():
            applications.apply_to_quest(applicant, quest.id)
            # Written inside the transaction, so it exists right now…
            self.assertEqual(Notification.objects.filter(recipient=giver).count(), 1)
            raise Boom()

        # …and is gone with everything else the transition did.
        self.assertEqual(Notification.objects.filter(recipient=giver).count(), 0)

    def test_the_push_is_not_dispatched_for_a_rolled_back_row(self) -> None:
        giver = make_user()
        device = PushDevice.objects.create(
            user=giver,
            expo_push_token="ExponentPushToken[aaaaaaaaaaaaaaaaaaaaaa]",
            platform="android",
            last_seen_at=timezone.now(),
        )

        with self.settings(
            PUSH_DISPATCHER="apps.notifications.tests.test_transactions.RecordingDispatcher"
        ):

            class Boom(Exception):
                pass

            with self.assertRaises(Boom), transaction.atomic():
                notify(recipient=giver, type=NotificationType.NEW_RATING)
                raise Boom()

        self.assertEqual(RecordingDispatcher.calls, [])
        self.assertTrue(PushDevice.objects.filter(id=device.id).exists())

    def test_the_push_is_dispatched_once_the_transaction_commits(self) -> None:
        giver = make_user()
        PushDevice.objects.create(
            user=giver,
            expo_push_token="ExponentPushToken[bbbbbbbbbbbbbbbbbbbbbb]",
            platform="ios",
            last_seen_at=timezone.now(),
        )

        with (
            self.settings(
                PUSH_DISPATCHER=(
                    "apps.notifications.tests.test_transactions.RecordingDispatcher"
                )
            ),
            self.captureOnCommitCallbacks(execute=True),
        ):
            notify(recipient=giver, type=NotificationType.NEW_RATING)

        self.assertEqual(
            RecordingDispatcher.calls,
            [(("ExponentPushToken[bbbbbbbbbbbbbbbbbbbbbb]",), "new_rating")],
        )

    def test_a_failing_dispatcher_does_not_fail_the_caller(self) -> None:
        giver = make_user()
        PushDevice.objects.create(
            user=giver,
            expo_push_token="ExponentPushToken[cccccccccccccccccccccc]",
            platform="android",
            last_seen_at=timezone.now(),
        )

        with (
            self.settings(
                PUSH_DISPATCHER=(
                    "apps.notifications.tests.test_transactions.BrokenDispatcher"
                )
            ),
            self.captureOnCommitCallbacks(execute=True),
        ):
            notification = notify(recipient=giver, type=NotificationType.NEW_RATING)

        self.assertIsNotNone(notification)

    def test_a_recipient_with_no_device_is_not_an_error(self) -> None:
        giver = make_user()

        with (
            self.settings(
                PUSH_DISPATCHER=(
                    "apps.notifications.tests.test_transactions.RecordingDispatcher"
                )
            ),
            self.captureOnCommitCallbacks(execute=True),
        ):
            notify(recipient=giver, type=NotificationType.NEW_RATING)

        self.assertEqual(RecordingDispatcher.calls, [])

    def test_the_payload_drops_nulls_and_coerces_identifiers(self) -> None:
        user = make_user()
        quest = make_quest(user)

        notification = notify(
            recipient=user,
            type=NotificationType.QUEST_EXPIRED,
            payload={
                "quest_id": quest.id,
                "refunded_amount": 50000,
                "nothing": None,
            },
        )

        assert notification is not None
        self.assertEqual(
            notification.payload,
            {"quest_id": str(quest.id), "refunded_amount": 50000},
        )

    def test_notify_many_writes_one_row_per_person(self) -> None:
        from apps.notifications.services import notify_many

        first = make_user()
        second = make_user()

        rows = notify_many(
            recipients=[first, second, first],
            type=NotificationType.QUEST_CANCELLED,
            payload={"quest_id": "x"},
        )

        self.assertEqual(len(rows), 2)
