"""Backfilling XP for quests paid before XP existed.

Without this, an account that completed seven quests before the feature shipped
sits at level 1 while a new account with three paid quests reaches level 2 — and
the level is a gate on applying, so the discrepancy blocks real work.
"""

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.gamification.models import XpTransaction
from apps.gamification.services import level_for
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import QuestApplication
from apps.quests.tests.helpers import fund, make_quest, make_user
from apps.wallet.services import hold_for_quest


def paid_quest_without_xp(giver, adventurer):
    """A paid quest as it looked before XP was awarded at payment.

    Written directly rather than through `confirm_completion`, because that path
    now awards XP — which is exactly what this fixture must not do.
    """
    fund(giver)
    quest = make_quest(giver, status=QuestStatus.COMPLETED)
    hold_for_quest(giver, quest)
    QuestApplication.objects.create(
        quest=quest,
        adventurer=adventurer,
        status=ApplicationStatus.ACCEPTED,
        decided_at=timezone.now(),
    )
    quest.status = QuestStatus.PAID
    quest.completed_at = timezone.now() - timedelta(days=1)
    quest.paid_at = timezone.now() - timedelta(days=1)
    quest.save(update_fields=["status", "completed_at", "paid_at"])
    return quest


class BackfillXpTests(TestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.adventurer = make_user()
        self.out = StringIO()

    def run_command(self, *args: str) -> str:
        call_command("backfill_xp", *args, stdout=self.out)
        return self.out.getvalue()

    def test_a_paid_quest_without_an_award_gets_one(self) -> None:
        quest = paid_quest_without_xp(self.giver, self.adventurer)

        output = self.run_command()

        self.assertIn("Awarded XP for 1 quest", output)
        self.assertTrue(
            XpTransaction.objects.filter(user=self.adventurer, quest=quest).exists()
        )

    def test_the_level_is_recomputed_after_the_backfill(self) -> None:
        for _ in range(3):
            paid_quest_without_xp(make_user(), self.adventurer)

        self.run_command()

        self.adventurer.refresh_from_db()
        self.assertEqual(self.adventurer.experience, 30)
        self.assertEqual(self.adventurer.level, level_for(30)[0])

    def test_an_award_that_already_exists_is_left_alone(self) -> None:
        quest = paid_quest_without_xp(self.giver, self.adventurer)
        XpTransaction.objects.create(
            user=self.adventurer, quest=quest, amount=10, reason="quest_paid"
        )

        self.assertIn("already has its XP award", self.run_command())
        self.assertEqual(XpTransaction.objects.count(), 1)

    def test_running_twice_awards_once(self) -> None:
        paid_quest_without_xp(self.giver, self.adventurer)

        self.run_command()
        self.assertIn("already has its XP award", self.run_command())

        self.assertEqual(XpTransaction.objects.count(), 1)

    def test_a_dry_run_writes_nothing(self) -> None:
        paid_quest_without_xp(self.giver, self.adventurer)

        output = self.run_command("--dry-run")

        self.assertIn("Would award XP for 1 quest", output)
        self.assertEqual(XpTransaction.objects.count(), 0)

    def test_an_unpaid_quest_is_not_awarded(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver, status=QuestStatus.COMPLETED)
        hold_for_quest(self.giver, quest)
        QuestApplication.objects.create(
            quest=quest,
            adventurer=self.adventurer,
            status=ApplicationStatus.ACCEPTED,
            decided_at=timezone.now(),
        )

        self.assertIn("already has its XP award", self.run_command())
        self.assertEqual(XpTransaction.objects.count(), 0)
