"""Every domain event that must produce a notification, end to end.

Each test drives the real service — the same one the endpoint calls — and then
reads the rows it produced. That is the point: a notification is a side effect of
a transition, so the test has to be about the transition, not about a helper that
writes rows.

The negative cases matter as much as the positive ones: an actor is not notified
about their own action, and a flagged evidence item is not announced as proof.
"""

from datetime import timedelta

from django.test import override_settings
from django.utils import timezone

from apps.notifications.enums import NotificationType
from apps.notifications.models import Notification
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import QuestApplication
from apps.quests.services import applications, lifecycle
from apps.quests.services.evidence import ValidatedEvidence, add_evidence
from apps.quests.services.moderation import ModerationVerdict
from apps.quests.tests.helpers import (
    attach_evidence,
    fund,
    make_quest,
    make_user,
)
from apps.ratings.services import submission as ratings
from apps.users.enums import Role
from apps.wallet.services import escrow
from apps.wallet.services.withdrawals import fail, settle
from config.testing import ThrottleIsolatedTestCase


def make_admin():
    """An account that may moderate.

    `apps.quests.tests.helpers.make_user` does not take a role — quest tests never
    need one — so the role is set here rather than widening that helper for a
    single caller.
    """
    user = make_user()
    user.role = Role.ADMIN
    user.save(update_fields=["role"])
    return user


class EmitterTestCase(ThrottleIsolatedTestCase):
    def notifications(self, user) -> list[Notification]:
        return list(Notification.objects.filter(recipient=user).order_by("seq"))

    def only(self, user) -> Notification:
        rows = self.notifications(user)
        self.assertEqual(len(rows), 1, f"expected one notification, got {len(rows)}")
        return rows[0]

    def types_for(self, user) -> list[str]:
        return [row.type for row in self.notifications(user)]


class ApplicationNotificationTests(EmitterTestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.applicant = make_user()
        self.quest = make_quest(self.giver)

    def test_applying_notifies_the_quest_giver(self) -> None:
        applications.apply_to_quest(self.applicant, self.quest.id)

        row = self.only(self.giver)
        self.assertEqual(row.type, NotificationType.NEW_APPLICATION)
        self.assertEqual(row.payload["quest_id"], str(self.quest.id))
        self.assertEqual(row.payload["quest_title"], self.quest.title)
        self.assertIn("application_id", row.payload)

    def test_the_applicant_is_not_notified_about_their_own_action(self) -> None:
        applications.apply_to_quest(self.applicant, self.quest.id)

        self.assertEqual(self.notifications(self.applicant), [])

    def test_approval_notifies_the_accepted_and_every_rejected_applicant(self) -> None:
        second = make_user()
        first_application = applications.apply_to_quest(
            self.applicant, self.quest.id
        ).application
        applications.apply_to_quest(second, self.quest.id)

        applications.approve_application(
            self.giver, self.quest.id, first_application.id
        )

        accepted = self.only(self.applicant)
        self.assertEqual(accepted.type, NotificationType.APPLICATION_APPROVED)
        self.assertEqual(accepted.payload["application_id"], str(first_application.id))

        rejected = self.only(second)
        self.assertEqual(rejected.type, NotificationType.APPLICATION_REJECTED)
        self.assertEqual(rejected.payload["quest_id"], str(self.quest.id))

    def test_rejection_notifies_only_the_rejected_applicant(self) -> None:
        application = applications.apply_to_quest(
            self.applicant, self.quest.id
        ).application
        Notification.objects.all().delete()

        applications.reject_application(self.giver, self.quest.id, application.id)

        row = self.only(self.applicant)
        self.assertEqual(row.type, NotificationType.APPLICATION_REJECTED)


class CancellationNotificationTests(EmitterTestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.applicant = make_user()
        self.quest = make_quest(self.giver)
        fund(self.giver)
        escrow.hold_for_quest(self.giver, self.quest)

    def test_cancelling_tells_every_closed_applicant_and_names_the_giver(self) -> None:
        applications.apply_to_quest(self.applicant, self.quest.id)
        Notification.objects.all().delete()

        lifecycle.cancel_quest(self.giver, self.quest.id)

        row = self.only(self.applicant)
        self.assertEqual(row.type, NotificationType.QUEST_CANCELLED)
        self.assertEqual(row.payload["cancelled_by"], "quest_giver")


class ReopenAndTimeoutNotificationTests(EmitterTestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.adventurer = make_user()
        self.quest = make_quest(self.giver)
        fund(self.giver)
        escrow.hold_for_quest(self.giver, self.quest)
        self.application = applications.apply_to_quest(
            self.adventurer, self.quest.id
        ).application
        applications.approve_application(self.giver, self.quest.id, self.application.id)
        Notification.objects.all().delete()

    def test_withdrawing_an_assignment_reopens_and_tells_the_giver(self) -> None:
        lifecycle.withdraw_assignment(self.adventurer, self.quest.id)

        row = self.only(self.giver)
        self.assertEqual(row.type, NotificationType.QUEST_REOPENED)
        self.assertEqual(row.payload["quest_id"], str(self.quest.id))

    def test_a_timed_out_assignment_tells_the_giver_it_reopened(self) -> None:
        # Just past the start window, and well before the quest deadline: the
        # difference is what makes this a reopen rather than an expiry.
        moment = lifecycle.start_window_closes_at(self.quest) + timedelta(minutes=1)

        lifecycle.timeout_assignments(now=moment)

        row = self.only(self.giver)
        self.assertEqual(row.type, NotificationType.ASSIGNMENT_TIMED_OUT)
        self.assertTrue(row.payload["reopened"])
        self.assertEqual(row.payload["application_id"], str(self.application.id))


class ExpiryNotificationTests(EmitterTestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.adventurer = make_user()
        self.quest = make_quest(self.giver)
        fund(self.giver)
        escrow.hold_for_quest(self.giver, self.quest)
        self.application = applications.apply_to_quest(
            self.adventurer, self.quest.id
        ).application
        applications.approve_application(self.giver, self.quest.id, self.application.id)
        lifecycle.start_work(self.adventurer, self.quest.id)
        Notification.objects.all().delete()

    def test_expiry_notifies_the_giver_with_the_refund_and_the_adventurer_of_the_cancel(
        self,
    ) -> None:
        lifecycle.expire_quests(now=self.quest.expires_at + timedelta(minutes=1))

        giver_row = self.only(self.giver)
        self.assertEqual(giver_row.type, NotificationType.QUEST_EXPIRED)
        self.assertEqual(giver_row.payload["refunded_amount"], 50_000)

        adventurer_row = self.only(self.adventurer)
        self.assertEqual(adventurer_row.type, NotificationType.QUEST_CANCELLED)
        self.assertEqual(adventurer_row.payload["cancelled_by"], "system_expiry")


class PayoutNotificationTests(EmitterTestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.adventurer = make_user()
        self.quest = make_quest(self.giver, status=QuestStatus.IN_PROGRESS)
        fund(self.giver)
        escrow.hold_for_quest(self.giver, self.quest)
        QuestApplication.objects.create(
            quest=self.quest,
            adventurer=self.adventurer,
            status=ApplicationStatus.ACCEPTED,
            decided_at=timezone.now(),
        )
        attach_evidence(self.quest, self.adventurer)
        Notification.objects.all().delete()

    def test_confirming_notifies_the_adventurer_with_the_split(self) -> None:
        lifecycle.complete_work(self.adventurer, self.quest.id)
        Notification.objects.all().delete()

        lifecycle.confirm_completion(self.giver, self.quest.id)

        row = self.only(self.adventurer)
        self.assertEqual(row.type, NotificationType.FUNDS_RELEASED)
        self.assertEqual(row.payload["quest_id"], str(self.quest.id))
        self.assertEqual(row.payload["amount"], 50_000)
        self.assertLess(row.payload["adventurer_net"], row.payload["amount"])

    def test_auto_release_sends_the_same_notification_as_a_manual_confirm(self) -> None:
        lifecycle.complete_work(self.adventurer, self.quest.id)
        # The deadline is written by `complete_work`, on the row it loaded — this
        # instance is stale until it is re-read.
        self.quest.refresh_from_db()
        Notification.objects.all().delete()

        lifecycle.auto_release_quests(
            now=self.quest.confirmation_deadline_at + timedelta(minutes=1)
        )

        row = self.only(self.adventurer)
        self.assertEqual(row.type, NotificationType.FUNDS_RELEASED)


class EvidenceNotificationTests(EmitterTestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.adventurer = make_user()
        self.quest = make_quest(self.giver, status=QuestStatus.IN_PROGRESS)
        QuestApplication.objects.create(
            quest=self.quest,
            adventurer=self.adventurer,
            status=ApplicationStatus.ACCEPTED,
            decided_at=timezone.now(),
        )
        self.validated = ValidatedEvidence(
            data=b"jpeg",
            content_type="image/jpeg",
            extension="jpg",
            width=800,
            height=600,
        )

    def upload(self):
        from unittest import mock

        with (
            mock.patch(
                "apps.quests.services.evidence._decode", return_value=self.validated
            ),
            mock.patch("apps.quests.services.evidence._store"),
        ):
            return add_evidence(self.adventurer, self.quest.id, object())

    def test_an_approved_upload_tells_the_giver(self) -> None:
        evidence = self.upload()

        row = self.only(self.giver)
        self.assertEqual(row.type, NotificationType.EVIDENCE_UPLOADED)
        self.assertEqual(row.payload["evidence_id"], str(evidence.id))

    @override_settings(
        EVIDENCE_MODERATOR="apps.notifications.tests.test_emitters.FlaggingModerator"
    )
    def test_a_flagged_upload_is_not_announced(self) -> None:
        self.upload()

        self.assertEqual(self.notifications(self.giver), [])


class FlaggingModerator:
    """A moderator that flags everything, for the negative case above."""

    def assess(self, *, width: int, height: int, byte_size: int) -> ModerationVerdict:
        return ModerationVerdict(status="flagged", reason="test")


class RatingNotificationTests(EmitterTestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.adventurer = make_user()
        self.quest = make_quest(self.giver, status=QuestStatus.PAID)
        QuestApplication.objects.create(
            quest=self.quest,
            adventurer=self.adventurer,
            status=ApplicationStatus.ACCEPTED,
            decided_at=timezone.now(),
        )
        self.quest.paid_at = timezone.now()
        self.quest.save(update_fields=["paid_at"])

    def test_rating_notifies_the_reviewee_not_the_reviewer(self) -> None:
        ratings.submit(self.giver, self.quest.id, {"score": 5})

        row = self.only(self.adventurer)
        self.assertEqual(row.type, NotificationType.NEW_RATING)
        self.assertEqual(row.payload["score"], 5)
        self.assertIn("rating_id", row.payload)
        self.assertEqual(self.notifications(self.giver), [])


class VerificationNotificationTests(EmitterTestCase):
    def setUp(self) -> None:
        from apps.users.models import VerificationSubmission

        self.user = make_user(verified=False)
        self.admin = make_admin()
        self.submission = VerificationSubmission.objects.create(
            user=self.user,
            id_number="3273010101900001",
            legal_name="Test Person",
            birth_date="1990-01-01",
            object_key="ktp/test.jpg",
            status="pending",
        )

    def test_approval_notifies_the_user_with_both_statuses(self) -> None:
        from apps.users.services import verification

        verification.approve(self.admin, self.submission.id, name_matches_document=True)

        row = self.only(self.user)
        self.assertEqual(row.type, NotificationType.VERIFICATION_APPROVED)
        self.assertEqual(row.payload["verification_status"], "verified")
        self.assertEqual(row.payload["account_status"], "active")

    def test_rejection_notifies_the_user_with_the_reason(self) -> None:
        from apps.users.services import verification

        verification.reject(self.admin, self.submission.id, "The photo was blurred.")

        row = self.only(self.user)
        self.assertEqual(row.type, NotificationType.VERIFICATION_REJECTED)
        self.assertEqual(row.payload["rejection_reason"], "The photo was blurred.")


class SanctionNotificationTests(EmitterTestCase):
    def test_lifting_a_sanction_notifies_the_account(self) -> None:
        from apps.users.services import sanctions

        user = make_user()
        admin = make_admin()
        sanctions.suspend(
            admin,
            user.id,
            {"reason": "Repeated no-shows", "sanction_expires_at": None},
        )
        Notification.objects.all().delete()

        sanctions.lift(
            admin,
            user.id,
            {
                "reason": "Appeal accepted",
                "confirm_verified": True,
                "sanction_reason_code": "appeal_accepted",
            },
        )

        row = self.only(user)
        self.assertEqual(row.type, NotificationType.SANCTION_LIFTED)
        self.assertEqual(row.payload["account_status"], "active")
        self.assertEqual(row.payload["reason_code"], "appeal_accepted")


class WithdrawalNotificationTests(EmitterTestCase):
    def setUp(self) -> None:
        from apps.users.models import VerificationSubmission
        from apps.wallet.enums import NameCheckedBy
        from apps.wallet.models import BankAccount
        from apps.wallet.services import withdrawals

        self.user = make_user()
        # A payout must match the legal name on an approved identity, so the
        # account needs one on file before a withdrawal is allowed at all.
        VerificationSubmission.objects.create(
            user=self.user,
            legal_name="Test Person",
            id_number="3201234567890123",
            status="approved",
        )
        fund(self.user, "200000")
        self.account = BankAccount.objects.create(
            user=self.user,
            bank_code="BCA",
            account_number="1234567890",
            account_holder_name="Test Person",
            name_checked_by=NameCheckedBy.IDENTITY,
        )
        self.withdrawal, _ = withdrawals.request_withdrawal(
            self.user,
            {
                "amount": "100000",
                "bank_account_id": str(self.account.id),
            },
        )

    def test_settling_notifies_the_owner(self) -> None:
        settle(self.withdrawal.id)

        row = self.only(self.user)
        self.assertEqual(row.type, NotificationType.WITHDRAWAL_SETTLED)
        self.assertEqual(row.payload["withdrawal_id"], str(self.withdrawal.id))
        self.assertEqual(row.payload["amount"], 100_000)

    def test_failing_notifies_the_owner_with_the_reason(self) -> None:
        fail(self.withdrawal.id, code="ACCOUNT_CLOSED")

        row = self.only(self.user)
        self.assertEqual(row.type, NotificationType.WITHDRAWAL_FAILED)
        self.assertEqual(row.payload["failure_reason"], "ACCOUNT_CLOSED")


class ModerationNotificationTests(EmitterTestCase):
    def test_an_admin_deletion_tells_the_closed_applicants(self) -> None:
        from apps.moderation.services import quests as moderation

        giver = make_user()
        applicant = make_user()
        admin = make_admin()
        quest = make_quest(giver)
        fund(giver)
        escrow.hold_for_quest(giver, quest)
        applications.apply_to_quest(applicant, quest.id)
        Notification.objects.all().delete()

        moderation.delete_quest(admin, quest.id, {"reason": "Prohibited activity"})

        row = self.only(applicant)
        self.assertEqual(row.type, NotificationType.QUEST_CANCELLED)
        self.assertEqual(row.payload["cancelled_by"], "admin")

    def test_banning_a_giver_tells_their_applicants(self) -> None:
        from apps.users.services import sanctions

        giver = make_user()
        applicant = make_user()
        admin = make_admin()
        quest = make_quest(giver)
        fund(giver)
        escrow.hold_for_quest(giver, quest)
        applications.apply_to_quest(applicant, quest.id)
        Notification.objects.all().delete()

        sanctions.ban(admin, giver.id, {"reason": "Fraudulent quests"})

        row = self.only(applicant)
        self.assertEqual(row.type, NotificationType.QUEST_CANCELLED)
        self.assertEqual(row.payload["cancelled_by"], "admin")
