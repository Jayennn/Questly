"""The rest of the lifecycle: start, complete, confirm, cancel.

The path tested end to end is publish → apply → approve → start → complete →
confirm, which is the only route to a terminal state that involves an Adventurer.
"""

from datetime import timedelta

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.wallet.services import hold_for_quest
from config.errors import ErrorCode

from .helpers import (
    QuestApiMixin,
    attach_evidence,
    fund,
    make_quest,
    make_user,
    publish_body,
)


def accepted_quest(giver, adventurer):
    """A quest with one accepted application, ready to start.

    Funds the giver and takes the escrow hold, because confirmation releases
    escrow and a quest with no hold cannot be paid.
    """
    fund(giver)
    quest = make_quest(giver)
    hold_for_quest(giver, quest)
    application = QuestApplication.objects.create(
        quest=quest,
        adventurer=adventurer,
        status=ApplicationStatus.ACCEPTED,
        decided_at=timezone.now(),
    )
    quest.status = QuestStatus.ACCEPTED
    quest.accepted_at = timezone.now()
    quest.save(update_fields=["status", "accepted_at"])
    return quest, application


class StartWorkTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.adventurer = make_user()
        self.quest, self.application = accepted_quest(self.giver, self.adventurer)

    def start(self, quest_id=None):
        return self.post(f"/api/v1/quests/{quest_id or self.quest.id}/start/", {})

    def test_the_assigned_adventurer_starts_the_work(self) -> None:
        self.authenticate(self.adventurer)

        response = self.start()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.body(response)["data"]["quest"]["status"], "in_progress")
        self.quest.refresh_from_db()
        self.assertEqual(self.quest.status, QuestStatus.IN_PROGRESS)
        self.assertIsNotNone(self.quest.started_at)

    def test_requires_authentication(self) -> None:
        self.assertEqual(self.start().status_code, 401)

    def test_a_non_participant_gets_not_found(self) -> None:
        self.authenticate(make_user())

        response = self.start()

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_FOUND
        )

    def test_the_quest_giver_cannot_start_their_own_quest(self) -> None:
        self.authenticate(self.giver)

        response = self.start()

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_FOUND
        )

    def test_a_quest_that_is_not_accepted_cannot_be_started(self) -> None:
        self.quest.status = QuestStatus.IN_PROGRESS
        self.quest.save()
        self.authenticate(self.adventurer)

        response = self.start()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_AWAITING_START
        )

    @override_settings(ASSIGNMENT_START_GRACE_HOURS=2)
    def test_starting_after_the_grace_window_is_refused(self) -> None:
        now = timezone.now()
        # start_by + 2h is in the past, but the deadline is still ahead.
        self.quest.start_by = now - timedelta(hours=3)
        self.quest.expires_at = now + timedelta(days=1)
        self.quest.save()
        self.authenticate(self.adventurer)

        response = self.start()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.START_WINDOW_CLOSED
        )
        self.quest.refresh_from_db()
        self.assertEqual(self.quest.status, QuestStatus.ACCEPTED)

    @override_settings(ASSIGNMENT_START_GRACE_HOURS=2)
    def test_starting_inside_the_grace_window_is_allowed(self) -> None:
        now = timezone.now()
        # 90 minutes late: inside a two-hour grace period.
        self.quest.start_by = now - timedelta(minutes=90)
        self.quest.expires_at = now + timedelta(days=1)
        self.quest.save()
        self.authenticate(self.adventurer)

        self.assertEqual(self.start().status_code, 200)


class CompleteWorkTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.adventurer = make_user()
        self.quest, _ = accepted_quest(self.giver, self.adventurer)
        self.quest.status = QuestStatus.IN_PROGRESS
        self.quest.started_at = timezone.now()
        self.quest.save()

    def complete(self):
        return self.post(f"/api/v1/quests/{self.quest.id}/complete/", {})

    def test_the_assigned_adventurer_completes_the_work(self) -> None:
        attach_evidence(self.quest, self.adventurer)
        self.authenticate(self.adventurer)

        response = self.complete()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.body(response)["data"]["quest"]["status"], "completed")
        self.quest.refresh_from_db()
        self.assertIsNotNone(self.quest.completed_at)

    def test_a_quest_with_no_evidence_cannot_be_completed(self) -> None:
        """E-34: completion is the assertion that the photos are the work.

        Without this the Quest Giver is asked to release escrow against the
        Adventurer's word, which is the state this change removes.
        """
        self.authenticate(self.adventurer)

        response = self.complete()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.EVIDENCE_REQUIRED
        )
        self.quest.refresh_from_db()
        self.assertEqual(self.quest.status, QuestStatus.IN_PROGRESS)

    def test_a_quest_that_is_not_in_progress_cannot_be_completed(self) -> None:
        self.quest.status = QuestStatus.ACCEPTED
        self.quest.save()
        attach_evidence(self.quest, self.adventurer)
        self.authenticate(self.adventurer)

        response = self.complete()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_IN_PROGRESS
        )

    def test_a_non_participant_gets_not_found(self) -> None:
        self.authenticate(make_user())

        response = self.complete()

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_FOUND
        )

    def test_completing_twice_is_refused(self) -> None:
        attach_evidence(self.quest, self.adventurer)
        self.authenticate(self.adventurer)
        self.complete()

        response = self.complete()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_IN_PROGRESS
        )


class ConfirmCompletionTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.adventurer = make_user()
        self.quest, _ = accepted_quest(self.giver, self.adventurer)
        self.quest.status = QuestStatus.COMPLETED
        self.quest.completed_at = timezone.now()
        self.quest.save()

    def confirm(self):
        return self.post(f"/api/v1/quests/{self.quest.id}/confirm/", {})

    def test_the_quest_giver_confirms_and_the_quest_is_paid(self) -> None:
        self.authenticate(self.giver)

        response = self.confirm()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.body(response)["data"]["quest"]["status"], "paid")
        self.quest.refresh_from_db()
        self.assertIsNotNone(self.quest.paid_at)

    def test_the_adventurer_cannot_confirm_their_own_work(self) -> None:
        self.authenticate(self.adventurer)

        response = self.confirm()

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_FOUND
        )

    def test_a_quest_that_is_not_completed_cannot_be_confirmed(self) -> None:
        self.quest.status = QuestStatus.IN_PROGRESS
        self.quest.save()
        self.authenticate(self.giver)

        response = self.confirm()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.QUEST_NOT_AWAITING_CONFIRMATION,
        )

    def test_confirming_twice_is_refused(self) -> None:
        self.authenticate(self.giver)
        self.confirm()

        response = self.confirm()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.QUEST_NOT_AWAITING_CONFIRMATION,
        )


class CancelQuestTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.adventurer = make_user()
        self.quest = make_quest(self.giver)

    def cancel(self, reason=None):
        body = {} if reason is None else {"reason": reason}
        return self.post(f"/api/v1/quests/{self.quest.id}/cancel/", body)

    def test_cancelling_an_open_quest(self) -> None:
        self.authenticate(self.giver)

        response = self.cancel("Changed my mind")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.body(response)["data"]["quest"]["status"], "cancelled")
        self.quest.refresh_from_db()
        self.assertEqual(self.quest.status, QuestStatus.CANCELLED)
        self.assertEqual(self.quest.cancellation_reason, "Changed my mind")
        self.assertIsNotNone(self.quest.cancelled_at)

    def test_cancelling_an_applied_quest_closes_the_applications(self) -> None:
        QuestApplication.objects.create(quest=self.quest, adventurer=self.adventurer)
        self.quest.status = QuestStatus.APPLIED
        self.quest.save()
        self.authenticate(self.giver)

        response = self.cancel()

        self.assertEqual(self.body(response)["data"]["closed_applications"], 1)
        application = QuestApplication.objects.get()
        self.assertEqual(application.status, ApplicationStatus.CANCELLED_BY_GIVER)
        self.assertIsNotNone(application.decided_at)

    def test_a_quest_with_an_accepted_adventurer_cannot_be_cancelled(self) -> None:
        quest, _ = accepted_quest(self.giver, self.adventurer)
        self.authenticate(self.giver)

        response = self.post(f"/api/v1/quests/{quest.id}/cancel/", {})

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_CANCELLABLE
        )
        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.ACCEPTED)

    def test_a_non_owner_cannot_cancel(self) -> None:
        self.authenticate(self.adventurer)

        response = self.cancel()

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_FOUND
        )

    def test_a_cancelled_quest_leaves_the_guild(self) -> None:
        self.authenticate(self.giver)
        self.cancel()

        viewer = make_user()
        self.authenticate(viewer)
        response = self.get("/api/v1/quests/?latitude=-7.771234&longitude=110.377890")

        self.assertEqual(self.body(response)["data"]["count"], 0)

    def test_a_reason_over_the_limit_is_rejected(self) -> None:
        self.authenticate(self.giver)

        response = self.cancel("x" * 301)

        self.assertEqual(response.status_code, 400)
        self.assertIn("reason", self.body(response)["error"]["details"])
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.VALIDATION_ERROR
        )
        self.quest.refresh_from_db()
        self.assertEqual(self.quest.status, QuestStatus.OPEN)


class FullLifecycleTests(QuestApiMixin):
    def test_publish_apply_approve_start_complete_confirm(self) -> None:
        self.api = APIClient()

        giver = make_user()
        adventurer = make_user()
        fund(giver)

        self.authenticate(giver)
        # The adventurer is level 1, and publish_body defaults to requiring 2.
        published = self.post("/api/v1/quests/", publish_body(minimum_level=1))
        self.assertEqual(published.status_code, 201)
        quest_id = self.body(published)["data"]["id"]

        self.authenticate(adventurer)
        applied = self.post(f"/api/v1/quests/{quest_id}/apply/", {})
        self.assertEqual(applied.status_code, 201)
        application_id = self.body(applied)["data"]["application"]["id"]

        self.authenticate(giver)
        approved = self.post(
            f"/api/v1/quests/{quest_id}/approve/", {"application_id": application_id}
        )
        self.assertEqual(approved.status_code, 200)

        self.authenticate(adventurer)
        self.assertEqual(
            self.post(f"/api/v1/quests/{quest_id}/start/", {}).status_code, 200
        )
        # Completion requires evidence (E-34); the row is what the service checks.
        attach_evidence(Quest.objects.get(id=quest_id), adventurer)
        self.assertEqual(
            self.post(f"/api/v1/quests/{quest_id}/complete/", {}).status_code, 200
        )

        self.authenticate(giver)
        self.assertEqual(
            self.post(f"/api/v1/quests/{quest_id}/confirm/", {}).status_code, 200
        )

        quest = Quest.objects.get(id=quest_id)
        self.assertEqual(quest.status, QuestStatus.PAID)
        self.assertIsNotNone(quest.accepted_at)
        self.assertIsNotNone(quest.started_at)
        self.assertIsNotNone(quest.completed_at)
        self.assertIsNotNone(quest.paid_at)
