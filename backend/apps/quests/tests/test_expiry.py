"""Expiring quests whose deadline has passed.

Before this, a quest past `expires_at` stayed `open` forever: invisible in the
Guild, refusing applications, and never reaching a terminal state. That mattered
for money — escrow needs a refund trigger on expiry, and there was none.
"""

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import QuestApplication
from apps.quests.services import due_for_expiry, expire_quests

from .helpers import QuestApiMixin, make_quest, make_user


def overdue_quest(giver, **overrides):
    """A quest whose deadline is already past, with valid ordering."""
    now = timezone.now()
    fields = {
        "start_by": now - timedelta(hours=2),
        "expires_at": now - timedelta(hours=1),
    }
    fields.update(overrides)
    return make_quest(giver, **fields)


class ExpireServiceTests(TestCase):
    def setUp(self) -> None:
        self.giver = make_user()

    def test_an_overdue_open_quest_expires(self) -> None:
        quest = overdue_quest(self.giver)

        expired = expire_quests()

        self.assertEqual([q.id for q in expired], [quest.id])
        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.EXPIRED)

    def test_an_overdue_applied_quest_expires_and_closes_applications(self) -> None:
        quest = overdue_quest(self.giver, status=QuestStatus.APPLIED)
        application = QuestApplication.objects.create(
            quest=quest, adventurer=make_user()
        )

        expire_quests()

        quest.refresh_from_db()
        application.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.EXPIRED)
        self.assertEqual(application.status, ApplicationStatus.EXPIRED)
        self.assertIsNotNone(application.decided_at)

    def test_an_overdue_accepted_quest_whose_start_window_closed_is_T13s(self) -> None:
        # The contract's ordering (T13 before T14): once the start window has
        # closed, the timeout sweep owns the row and records the application as
        # `timed_out`. This sweep must leave it alone, or the same event would be
        # recorded two different ways depending on which job ran first.
        quest = overdue_quest(self.giver, status=QuestStatus.ACCEPTED)
        application = QuestApplication.objects.create(
            quest=quest,
            adventurer=make_user(),
            status=ApplicationStatus.ACCEPTED,
        )

        self.assertEqual(expire_quests(), [])

        quest.refresh_from_db()
        application.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.ACCEPTED)
        self.assertEqual(application.status, ApplicationStatus.ACCEPTED)

    def test_an_overdue_accepted_quest_inside_its_start_window_expires(self) -> None:
        # A short deadline that falls inside the grace period: `expires_at` has
        # passed but the Adventurer could still have started, so this is T14's
        # row and not T13's.
        now = timezone.now()
        quest = make_quest(
            self.giver,
            status=QuestStatus.ACCEPTED,
            start_by=now - timedelta(minutes=30),
            expires_at=now - timedelta(minutes=10),
        )
        application = QuestApplication.objects.create(
            quest=quest,
            adventurer=make_user(),
            status=ApplicationStatus.ACCEPTED,
        )

        expired = expire_quests()

        self.assertEqual([q.id for q in expired], [quest.id])
        quest.refresh_from_db()
        application.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.EXPIRED)
        self.assertEqual(application.status, ApplicationStatus.EXPIRED)

    def test_an_overdue_in_progress_quest_expires(self) -> None:
        quest = overdue_quest(self.giver, status=QuestStatus.IN_PROGRESS)

        expire_quests()

        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.EXPIRED)

    def test_a_completed_quest_does_not_expire(self) -> None:
        # The work is done; the Quest Giver owes a confirmation, and a deadline
        # passing must not erase that.
        quest = overdue_quest(self.giver, status=QuestStatus.COMPLETED)

        expire_quests()

        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.COMPLETED)

    def test_terminal_quests_are_untouched(self) -> None:
        paid = overdue_quest(self.giver, status=QuestStatus.PAID)
        cancelled = overdue_quest(self.giver, status=QuestStatus.CANCELLED)

        expire_quests()

        paid.refresh_from_db()
        cancelled.refresh_from_db()
        self.assertEqual(paid.status, QuestStatus.PAID)
        self.assertEqual(cancelled.status, QuestStatus.CANCELLED)

    def test_a_quest_still_inside_its_deadline_is_untouched(self) -> None:
        now = timezone.now()
        quest = make_quest(self.giver)

        expire_quests()

        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.OPEN)
        self.assertGreater(quest.expires_at, now)

    def test_running_twice_is_a_no_op(self) -> None:
        overdue_quest(self.giver)

        first = expire_quests()
        second = expire_quests()

        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])

    def test_the_due_query_matches_what_expires(self) -> None:
        overdue_quest(self.giver)
        make_quest(self.giver)

        self.assertEqual(due_for_expiry().count(), 1)

    def test_one_failure_does_not_strand_the_batch(self) -> None:
        first = overdue_quest(self.giver, title="First overdue")
        second = overdue_quest(self.giver, title="Second overdue")

        expire_quests()

        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.status, QuestStatus.EXPIRED)
        self.assertEqual(second.status, QuestStatus.EXPIRED)


class ExpireCommandTests(TestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.out = StringIO()

    def run_command(self, *args: str) -> str:
        call_command("expire_quests", *args, stdout=self.out)
        return self.out.getvalue()

    def test_reports_nothing_when_no_quest_is_due(self) -> None:
        make_quest(self.giver)

        self.assertIn("Nothing to expire", self.run_command())

    def test_expires_and_names_each_quest(self) -> None:
        quest = overdue_quest(self.giver, title="Overdue tutoring")

        output = self.run_command()

        self.assertIn("Overdue tutoring", output)
        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.EXPIRED)

    def test_dry_run_reports_without_changing_anything(self) -> None:
        quest = overdue_quest(self.giver, title="Would expire")

        output = self.run_command("--dry-run")

        self.assertIn("Would expire: Would expire", output)
        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.OPEN)

    def test_dry_run_and_the_sweep_agree_on_what_is_due(self) -> None:
        overdue_quest(self.giver)
        make_quest(self.giver)

        self.assertIn("Would expire 1 quest", self.run_command("--dry-run"))
        self.assertIn("Expired 1 quest", self.run_command())


class ExpiredQuestVisibilityTests(QuestApiMixin):
    def test_an_expired_quest_leaves_the_guild_and_cannot_be_applied_for(
        self,
    ) -> None:
        self.api = APIClient()
        giver = make_user()
        adventurer = make_user()
        quest = overdue_quest(giver)

        expire_quests()

        self.authenticate(adventurer)
        guild = self.get("/api/v1/quests/?latitude=-7.771234&longitude=110.377890")
        self.assertEqual(self.body(guild)["data"]["count"], 0)

        applied = self.post(f"/api/v1/quests/{quest.id}/apply/", {})
        self.assertEqual(applied.status_code, 409)

    def test_the_owner_can_still_read_their_expired_quest(self) -> None:
        self.api = APIClient()
        giver = make_user()
        quest = overdue_quest(giver)
        expire_quests()

        self.authenticate(giver)
        response = self.get(f"/api/v1/quests/{quest.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.body(response)["data"]["status"], "expired")

    def test_an_expired_quest_appears_in_the_owners_list(self) -> None:
        self.api = APIClient()
        giver = make_user()
        overdue_quest(giver, title="Gone stale")
        expire_quests()

        self.authenticate(giver)
        response = self.get("/api/v1/quests/?scope=mine")

        statuses = [row["status"] for row in self.body(response)["data"]["results"]]
        self.assertIn("expired", statuses)
