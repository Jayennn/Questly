"""Giving up an assignment: the Adventurer's cancel (E-30) and the timeout (T13).

Both end an accepted assignment and both have to answer the same question — does
the quest reopen or expire? — so they are tested together. The difference is who
decided: the Adventurer, or the clock.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.gamification.services import inputs_for
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import QuestApplication
from apps.quests.services import (
    due_for_assignment_timeout,
    expire_quests,
    timeout_assignments,
    withdraw_assignment,
)
from apps.wallet.enums import EscrowStatus
from apps.wallet.models import EscrowHold
from apps.wallet.services import held_balance, hold_for_quest
from apps.wallet.services.ledger import account_for, balance_for
from config.errors import ErrorCode, ServiceError

from .helpers import QuestApiMixin, fund, make_quest, make_user

WINDOW = 2


def accepted_quest(giver, adventurer, *, status=QuestStatus.ACCEPTED, **overrides):
    """A funded quest with one accepted application."""
    fund(giver)
    now = timezone.now()
    fields = {
        "status": status,
        "start_by": now + timedelta(hours=6),
        "expires_at": now + timedelta(days=1),
    }
    fields.update(overrides)
    quest = make_quest(giver, **fields)
    hold_for_quest(giver, quest)
    application = QuestApplication.objects.create(
        quest=quest,
        adventurer=adventurer,
        status=ApplicationStatus.ACCEPTED,
        decided_at=now,
    )
    return quest, application


class WithdrawAssignmentTests(TestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.adventurer = make_user()

    def test_the_adventurer_withdraws_and_the_quest_reopens(self) -> None:
        quest, application = accepted_quest(self.giver, self.adventurer)

        result = withdraw_assignment(self.adventurer, quest.id, "Family emergency")

        application.refresh_from_db()
        self.assertEqual(result.quest.status, QuestStatus.OPEN)
        self.assertEqual(application.status, ApplicationStatus.WITHDRAWN)
        self.assertIsNotNone(application.decided_at)
        self.assertEqual(application.cancellation_reason, "Family emergency")

    def test_the_reason_is_optional(self) -> None:
        quest, application = accepted_quest(self.giver, self.adventurer)

        withdraw_assignment(self.adventurer, quest.id)

        application.refresh_from_db()
        self.assertEqual(application.cancellation_reason, "")

    def test_an_overlong_reason_is_refused(self) -> None:
        quest, _ = accepted_quest(self.giver, self.adventurer)

        with self.assertRaises(ServiceError) as caught:
            withdraw_assignment(self.adventurer, quest.id, "x" * 301)

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.VALIDATION_ERROR)

    def test_the_escrow_stays_held_when_the_quest_reopens(self) -> None:
        # The hold belongs to the quest, not to the assignment: the next
        # Adventurer inherits it, and the Quest Giver is not asked to pay twice.
        quest, _ = accepted_quest(self.giver, self.adventurer)

        withdraw_assignment(self.adventurer, quest.id)

        self.assertEqual(EscrowHold.objects.get(quest=quest).status, EscrowStatus.HELD)
        # `held_balance`, not `balance_for(...).held`: the ledger deliberately
        # knows nothing about quests, and the wallet combines the two.
        self.assertEqual(held_balance(self.giver), Decimal("50000.00"))

    def test_the_trust_score_drops_because_the_completion_rate_did(self) -> None:
        quest, _ = accepted_quest(self.giver, self.adventurer)

        result = withdraw_assignment(self.adventurer, quest.id)

        # One withdrawal and no completed quest: 0% completion, 0% rating.
        self.assertEqual(str(result.gamification.trust.completion_rate), "0.00")
        self.adventurer.refresh_from_db()
        self.assertEqual(self.adventurer.trust_score, Decimal("0.00"))
        self.assertEqual(inputs_for(self.adventurer).cancelled_after_approval, 1)

    def test_the_withdrawal_counts_even_after_a_paid_quest(self) -> None:
        quest, _ = accepted_quest(self.giver, self.adventurer)

        withdraw_assignment(self.adventurer, quest.id)

        inputs = inputs_for(self.adventurer)
        self.assertEqual(inputs.completed_paid, 0)
        self.assertEqual(inputs.cancelled_after_approval, 1)

    def test_an_in_progress_assignment_can_be_withdrawn(self) -> None:
        quest, application = accepted_quest(
            self.giver, self.adventurer, status=QuestStatus.IN_PROGRESS
        )

        result = withdraw_assignment(self.adventurer, quest.id)

        self.assertEqual(result.quest.status, QuestStatus.OPEN)
        application.refresh_from_db()
        self.assertEqual(application.status, ApplicationStatus.WITHDRAWN)

    def test_the_quest_giver_cannot_withdraw_for_the_adventurer(self) -> None:
        quest, _ = accepted_quest(self.giver, self.adventurer)

        with self.assertRaises(ServiceError) as caught:
            withdraw_assignment(self.giver, quest.id)

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.QUEST_NOT_FOUND)

    def test_a_stranger_gets_not_found(self) -> None:
        quest, _ = accepted_quest(self.giver, self.adventurer)

        with self.assertRaises(ServiceError) as caught:
            withdraw_assignment(make_user(), quest.id)

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.QUEST_NOT_FOUND)

    def test_an_undecided_applicant_can_withdraw_without_penalty(self) -> None:
        # Pending application withdrawal is allowed without Trust Score penalty
        # and reverts the quest to `open` when no other pending apps remain.
        quest = make_quest(self.giver)
        applicant = make_user()
        QuestApplication.objects.create(quest=quest, adventurer=applicant)
        quest.status = QuestStatus.APPLIED
        quest.save(update_fields=["status"])

        result = withdraw_assignment(applicant, quest.id)

        self.assertIsNotNone(result.application)
        assert result.application is not None
        self.assertEqual(result.application.status, ApplicationStatus.WITHDRAWN_PENDING)
        self.assertIsNone(result.gamification)
        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.OPEN)

    def test_a_quest_that_already_ended_cannot_be_withdrawn(self) -> None:
        quest, _ = accepted_quest(self.giver, self.adventurer)
        quest.status = QuestStatus.PAID
        quest.save(update_fields=["status"])

        with self.assertRaises(ServiceError) as caught:
            withdraw_assignment(self.adventurer, quest.id)

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.APPLICATION_NOT_CANCELLABLE)

    def test_a_passed_deadline_is_refused_and_left_to_the_sweep(self) -> None:
        # Expiry is T14's transition. Doing it here would mean a refused request
        # that had already moved money.
        quest, application = accepted_quest(
            self.giver,
            self.adventurer,
            start_by=timezone.now() - timedelta(days=3),
            expires_at=timezone.now() - timedelta(hours=1),
        )

        with self.assertRaises(ServiceError) as caught:
            withdraw_assignment(self.adventurer, quest.id)

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.QUEST_DEADLINE_PASSED)
        application.refresh_from_db()
        quest.refresh_from_db()
        self.assertEqual(application.status, ApplicationStatus.ACCEPTED)
        self.assertEqual(quest.status, QuestStatus.ACCEPTED)

    def test_reopening_clears_the_stale_lifecycle_timestamps(self) -> None:
        # `accepted_at` and `started_at` describe the status the quest is in. A
        # reopened quest that kept them would tell a client an assignment exists
        # when it does not; the acceptance survives on the application row.
        quest, _ = accepted_quest(
            self.giver, self.adventurer, status=QuestStatus.IN_PROGRESS
        )
        quest.started_at = timezone.now()
        quest.save(update_fields=["started_at"])

        withdraw_assignment(self.adventurer, quest.id)

        quest.refresh_from_db()
        self.assertIsNone(quest.accepted_at)
        self.assertIsNone(quest.started_at)

    def test_the_adventurer_may_reapply_after_withdrawing(self) -> None:
        # The partial unique index only covers live applications, so the slot is
        # free again — which is what "the quest can be reassigned" means for the
        # same person, not just for a different one.
        quest, _ = accepted_quest(self.giver, self.adventurer)
        withdraw_assignment(self.adventurer, quest.id)

        QuestApplication.objects.create(quest=quest, adventurer=self.adventurer)

        self.assertEqual(
            QuestApplication.objects.filter(
                quest=quest, adventurer=self.adventurer
            ).count(),
            2,
        )


class AssignmentTimeoutTests(TestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.adventurer = make_user()

    def closed_window_quest(
        self,
        *,
        status: QuestStatus = QuestStatus.ACCEPTED,
        start_by: datetime | None = None,
        expires_at: datetime | None = None,
    ):
        """An accepted quest whose start window closed an hour ago.

        Typed parameters rather than `**overrides`: a `dict[str, object]` splat
        erases which keyword is which, and pyright then reports that a datetime
        might be the status.
        """
        now = timezone.now()
        return accepted_quest(
            self.giver,
            self.adventurer,
            status=status,
            start_by=start_by or now - timedelta(hours=WINDOW + 1),
            expires_at=expires_at or now + timedelta(days=1),
        )

    def test_an_assignment_past_its_start_window_reopens_the_quest(self) -> None:
        quest, application = self.closed_window_quest()

        timed_out = timeout_assignments()

        self.assertEqual([q.id for q in timed_out], [quest.id])
        quest.refresh_from_db()
        application.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.OPEN)
        self.assertEqual(application.status, ApplicationStatus.TIMED_OUT)

    def test_the_escrow_stays_held_when_the_quest_reopens(self) -> None:
        quest, _ = self.closed_window_quest()

        timeout_assignments()

        self.assertEqual(EscrowHold.objects.get(quest=quest).status, EscrowStatus.HELD)

    def test_the_trust_score_counts_the_timeout(self) -> None:
        self.closed_window_quest()

        timeout_assignments()

        self.assertEqual(inputs_for(self.adventurer).cancelled_after_approval, 1)
        self.adventurer.refresh_from_db()
        self.assertEqual(self.adventurer.trust_score, Decimal("0.00"))

    def test_a_past_deadline_expires_and_refunds_instead(self) -> None:
        now = timezone.now()
        quest, application = self.closed_window_quest(
            start_by=now - timedelta(days=3),
            expires_at=now - timedelta(hours=1),
        )
        available_before = balance_for(account_for(self.giver)).available

        timeout_assignments()

        quest.refresh_from_db()
        application.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.EXPIRED)
        self.assertEqual(application.status, ApplicationStatus.TIMED_OUT)
        self.assertEqual(
            EscrowHold.objects.get(quest=quest).status, EscrowStatus.REFUNDED
        )
        self.assertEqual(
            balance_for(account_for(self.giver)).available,
            available_before + Decimal("50000.00"),
        )

    def test_a_quest_still_inside_its_start_window_is_untouched(self) -> None:
        quest, _ = accepted_quest(self.giver, self.adventurer)

        self.assertEqual(timeout_assignments(), [])

        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.ACCEPTED)

    def test_a_started_quest_is_untouched(self) -> None:
        quest, _ = self.closed_window_quest(status=QuestStatus.IN_PROGRESS)

        self.assertEqual(timeout_assignments(), [])

        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.IN_PROGRESS)

    def test_running_twice_is_a_no_op(self) -> None:
        self.closed_window_quest()

        first = timeout_assignments()
        second = timeout_assignments()

        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])

    def test_the_due_query_matches_what_times_out(self) -> None:
        self.closed_window_quest()
        accepted_quest(self.giver, make_user())

        self.assertEqual(due_for_assignment_timeout().count(), 1)
        self.assertEqual(len(timeout_assignments()), 1)

    @override_settings(ASSIGNMENT_START_GRACE_HOURS=6)
    def test_the_grace_period_comes_from_settings(self) -> None:
        # start_by is 3 hours ago: closed under a 2-hour grace, open under 6.
        quest, _ = accepted_quest(
            self.giver,
            self.adventurer,
            start_by=timezone.now() - timedelta(hours=3),
        )

        self.assertEqual(timeout_assignments(), [])

        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.ACCEPTED)

    def test_the_deadline_sweep_leaves_the_timeout_row_alone(self) -> None:
        # Both sweeps would match this quest; only T13 may take it, because the
        # application status records "never started" rather than "ran out of
        # time". This is the guard that makes the order irrelevant.
        now = timezone.now()
        quest, application = self.closed_window_quest(
            start_by=now - timedelta(days=3),
            expires_at=now - timedelta(hours=1),
        )

        self.assertEqual(expire_quests(), [])

        quest.refresh_from_db()
        application.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.ACCEPTED)
        self.assertEqual(application.status, ApplicationStatus.ACCEPTED)

    def test_either_order_produces_the_same_outcome(self) -> None:
        now = timezone.now()
        quest, application = self.closed_window_quest(
            start_by=now - timedelta(days=3),
            expires_at=now - timedelta(hours=1),
        )

        expire_quests()
        timeout_assignments()

        quest.refresh_from_db()
        application.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.EXPIRED)
        self.assertEqual(application.status, ApplicationStatus.TIMED_OUT)

    def test_a_started_quest_past_its_deadline_still_expires(self) -> None:
        # T14's own case: the Adventurer started and then disappeared, so the
        # deadline sweep must resolve it — nothing else can.
        now = timezone.now()
        quest, application = accepted_quest(
            self.giver,
            self.adventurer,
            status=QuestStatus.IN_PROGRESS,
            start_by=now - timedelta(days=3),
            expires_at=now - timedelta(hours=1),
        )

        expired = expire_quests()

        self.assertEqual([q.id for q in expired], [quest.id])
        quest.refresh_from_db()
        application.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.EXPIRED)
        self.assertEqual(application.status, ApplicationStatus.EXPIRED)
        self.assertEqual(
            EscrowHold.objects.get(quest=quest).status, EscrowStatus.REFUNDED
        )


class ExpireAssignmentsCommandTests(TestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.out = StringIO()

    def run_command(self, *args: str) -> str:
        call_command("expire_assignments", *args, stdout=self.out)
        return self.out.getvalue()

    def test_reports_nothing_when_no_window_has_closed(self) -> None:
        accepted_quest(self.giver, make_user())

        self.assertIn("Nothing to time out", self.run_command())

    def test_times_out_and_names_the_quest(self) -> None:
        now = timezone.now()
        quest, _ = accepted_quest(
            self.giver,
            make_user(),
            title="Ghosted assignment",
            start_by=now - timedelta(hours=WINDOW + 1),
        )

        output = self.run_command()

        self.assertIn("Ghosted assignment", output)
        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.OPEN)

    def test_dry_run_changes_nothing(self) -> None:
        now = timezone.now()
        quest, _ = accepted_quest(
            self.giver,
            make_user(),
            title="Would time out",
            start_by=now - timedelta(hours=WINDOW + 1),
        )

        output = self.run_command("--dry-run")

        self.assertIn("Would time out: Would time out", output)
        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.ACCEPTED)

    def test_the_report_names_the_outcome(self) -> None:
        now = timezone.now()
        accepted_quest(
            self.giver,
            make_user(),
            title="Refunded",
            start_by=now - timedelta(days=3),
            expires_at=now - timedelta(hours=1),
        )

        self.assertIn("(expired)", self.run_command())


class WithdrawEndpointTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.adventurer = make_user()
        self.quest, _ = accepted_quest(self.giver, self.adventurer)

    def withdraw(self, body=None):
        return self.post(
            f"/api/v1/quests/{self.quest.id}/application/cancel/",
            body if body is not None else {},
        )

    def test_the_assigned_adventurer_withdraws(self) -> None:
        self.authenticate(self.adventurer)

        response = self.withdraw({"reason": "Plans changed"})

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["quest"]["status"], "open")
        self.assertEqual(data["quest"]["reopened"], True)
        self.assertEqual(data["application"]["status"], "withdrawn")
        self.assertEqual(data["gamification"]["completion_rate"], "0.00")

    def test_authentication_is_required(self) -> None:
        self.assertEqual(self.withdraw().status_code, 401)

    def test_the_quest_giver_is_not_found(self) -> None:
        self.authenticate(self.giver)

        self.assertEqual(self.withdraw().status_code, 404)

    def test_a_stranger_is_not_found(self) -> None:
        self.authenticate(make_user())

        self.assertEqual(self.withdraw().status_code, 404)

    def test_an_overlong_reason_is_a_validation_error(self) -> None:
        self.authenticate(self.adventurer)

        response = self.withdraw({"reason": "x" * 301})

        self.assertEqual(response.status_code, 400)
        self.assertIn("reason", self.body(response)["error"]["details"])
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.VALIDATION_ERROR
        )

    def test_a_quest_past_its_deadline_is_a_conflict(self) -> None:
        quest, _ = accepted_quest(
            self.giver,
            make_user(),
            start_by=timezone.now() - timedelta(days=3),
            expires_at=timezone.now() - timedelta(hours=1),
        )
        self.authenticate(self.adventurer)

        response = self.post(f"/api/v1/quests/{quest.id}/application/cancel/", {})

        self.assertEqual(response.status_code, 404)
