"""Auto-releasing a completed quest whose Quest Giver never confirms.

The gap this closes: `completed` waited for the Quest Giver indefinitely, so a
payer who stopped answering left the Adventurer's money in escrow forever. The
payout is the same one a manual confirmation makes — same function — and the
only difference is who triggers it.

The deadline is stored on the quest at completion rather than derived at sweep
time, so changing the configured window cannot move a promise already made.
"""

from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import QuestApplication
from apps.quests.services import (
    auto_release_quests,
    complete_work,
    due_for_auto_release,
)
from apps.wallet.enums import EscrowStatus
from apps.wallet.models import EscrowHold
from apps.wallet.services.ledger import account_for, balance_for

from .helpers import attach_evidence, fund, make_quest, make_user

WINDOW = 24


def in_progress_quest(giver, adventurer):
    """A funded quest with an accepted adventurer, ready to be completed."""
    from apps.wallet.services import hold_for_quest

    fund(giver)
    quest = make_quest(giver, status=QuestStatus.IN_PROGRESS)
    hold_for_quest(giver, quest)
    QuestApplication.objects.create(
        quest=quest,
        adventurer=adventurer,
        status=ApplicationStatus.ACCEPTED,
        decided_at=timezone.now(),
    )
    return quest


def completed_quest(giver, adventurer, *, deadline_in_hours=0, **overrides):
    """A completed quest whose confirmation deadline is `deadline_in_hours` away.

    The default is due now: the sweep reads `confirmation_deadline_at`, so that
    column is what a test must place, not `completed_at`. Takes the escrow hold
    because auto-release pays it out; a quest with no hold cannot be released,
    which is a separate test.
    """
    from apps.wallet.services import hold_for_quest

    fund(giver)
    now = timezone.now()
    fields = {
        "status": QuestStatus.COMPLETED,
        "completed_at": now - timedelta(hours=WINDOW + 1),
        "confirmation_deadline_at": now + timedelta(hours=deadline_in_hours),
    }
    fields.update(overrides)
    quest = make_quest(giver, **fields)
    hold_for_quest(giver, quest)
    QuestApplication.objects.create(
        quest=quest,
        adventurer=adventurer,
        status=ApplicationStatus.ACCEPTED,
        decided_at=now,
    )
    return quest


class CompletionWritesTheDeadlineTests(TestCase):
    """The deadline is a promise made at completion, not a value read from config."""

    def setUp(self) -> None:
        self.giver = make_user()
        self.adventurer = make_user()

    def test_completing_sets_the_deadline_from_the_configured_window(self) -> None:
        quest = in_progress_quest(self.giver, self.adventurer)

        attach_evidence(quest, self.adventurer)
        complete_work(self.adventurer, quest.id)

        quest.refresh_from_db()
        self.assertIsNotNone(quest.confirmation_deadline_at)
        self.assertEqual(
            quest.confirmation_deadline_at - quest.completed_at,
            timedelta(hours=WINDOW),
        )

    def test_a_later_change_to_the_window_does_not_move_an_existing_deadline(
        self,
    ) -> None:
        quest = in_progress_quest(self.giver, self.adventurer)
        attach_evidence(quest, self.adventurer)
        complete_work(self.adventurer, quest.id)
        quest.refresh_from_db()
        promised = quest.confirmation_deadline_at

        with override_settings(AUTO_RELEASE_HOURS=48):
            quest.refresh_from_db()

        self.assertEqual(quest.confirmation_deadline_at, promised)

    @override_settings(AUTO_RELEASE_ENABLED=False)
    def test_no_deadline_is_written_when_the_sweep_is_disabled(self) -> None:
        # A promise the worker will not keep is worse than no promise: the quest
        # waits for a manual confirmation and the API reports no deadline.
        quest = in_progress_quest(self.giver, self.adventurer)

        attach_evidence(quest, self.adventurer)
        complete_work(self.adventurer, quest.id)

        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.COMPLETED)
        self.assertIsNone(quest.confirmation_deadline_at)


class AutoReleaseServiceTests(TestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.adventurer = make_user()

    def test_a_quest_past_the_deadline_is_paid(self) -> None:
        quest = completed_quest(self.giver, self.adventurer)

        released = auto_release_quests()

        self.assertEqual([q.id for q in released], [quest.id])
        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.PAID)
        self.assertIsNotNone(quest.paid_at)

    def test_the_payout_is_the_same_one_a_confirmation_makes(self) -> None:
        # 50 000 at 10 percent: 45 000 net, 5 000 commission.
        quest = completed_quest(self.giver, self.adventurer)

        auto_release_quests()

        adventurer_balance = balance_for(account_for(self.adventurer)).available
        self.assertEqual(adventurer_balance, Decimal("45000.00"))
        hold = EscrowHold.objects.get(quest=quest)
        self.assertEqual(hold.status, EscrowStatus.RELEASED)
        self.assertIsNotNone(hold.released_at)

    def test_a_quest_inside_the_window_is_untouched(self) -> None:
        quest = completed_quest(self.giver, self.adventurer, deadline_in_hours=23)

        self.assertEqual(auto_release_quests(), [])

        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.COMPLETED)
        self.assertEqual(
            balance_for(account_for(self.adventurer)).available, Decimal("0.00")
        )

    def test_a_quest_completed_while_disabled_is_never_paid_retroactively(
        self,
    ) -> None:
        # The column is null, so enabling the sweep later does not release it.
        quest = completed_quest(
            self.giver, self.adventurer, confirmation_deadline_at=None
        )

        self.assertEqual(auto_release_quests(), [])

        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.COMPLETED)

    @override_settings(AUTO_RELEASE_ENABLED=False)
    def test_the_sweep_pays_nothing_when_disabled(self) -> None:
        quest = completed_quest(self.giver, self.adventurer)

        self.assertEqual(auto_release_quests(), [])

        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.COMPLETED)
        self.assertEqual(
            balance_for(account_for(self.adventurer)).available, Decimal("0.00")
        )

    def test_a_quest_that_is_not_completed_is_untouched(self) -> None:
        # A past deadline on a quest that moved on must not be paid out: the
        # status decides, not the timestamp.
        quest = completed_quest(
            self.giver, self.adventurer, status=QuestStatus.IN_PROGRESS
        )

        self.assertEqual(auto_release_quests(), [])

        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.IN_PROGRESS)

    def test_running_twice_is_a_no_op(self) -> None:
        completed_quest(self.giver, self.adventurer)

        first = auto_release_quests()
        second = auto_release_quests()

        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])

    def test_a_confirmed_quest_is_not_released_again(self) -> None:
        from apps.quests.services import confirm_completion

        quest = completed_quest(self.giver, self.adventurer)
        confirm_completion(self.giver, quest.id)

        self.assertEqual(auto_release_quests(), [])

        # The Adventurer was paid once, not twice.
        self.assertEqual(
            balance_for(account_for(self.adventurer)).available,
            Decimal("45000.00"),
        )

    def test_one_broken_quest_does_not_strand_the_others(self) -> None:
        # A completed quest with no escrow hold cannot be released. It must not
        # stop the rest of the sweep from paying people who are owed money.
        broken = make_quest(
            self.giver,
            status=QuestStatus.COMPLETED,
            completed_at=timezone.now() - timedelta(hours=WINDOW + 1),
            confirmation_deadline_at=timezone.now() - timedelta(hours=1),
        )
        QuestApplication.objects.create(
            quest=broken,
            adventurer=self.adventurer,
            status=ApplicationStatus.ACCEPTED,
            decided_at=timezone.now(),
        )
        healthy = completed_quest(self.giver, make_user())

        released = auto_release_quests()

        self.assertEqual([q.id for q in released], [healthy.id])
        broken.refresh_from_db()
        self.assertEqual(broken.status, QuestStatus.COMPLETED)

    def test_the_due_query_matches_what_is_released(self) -> None:
        completed_quest(self.giver, self.adventurer)
        completed_quest(self.giver, make_user(), deadline_in_hours=23)

        self.assertEqual(due_for_auto_release().count(), 1)
        self.assertEqual(len(auto_release_quests()), 1)


class AutoReleaseCommandTests(TestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.out = StringIO()

    def run_command(self, *args: str) -> str:
        call_command("auto_release", *args, stdout=self.out)
        return self.out.getvalue()

    def test_reports_nothing_when_no_quest_is_due(self) -> None:
        self.assertIn("Nothing to release", self.run_command())

    def test_releases_and_names_each_quest(self) -> None:
        quest = completed_quest(self.giver, make_user(), title="Tutoring run")

        output = self.run_command()

        self.assertIn("Tutoring run", output)
        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.PAID)

    def test_dry_run_reports_without_moving_money(self) -> None:
        quest = completed_quest(self.giver, make_user(), title="Would release")

        output = self.run_command("--dry-run")

        self.assertIn("Would release: Would release", output)
        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.COMPLETED)
        self.assertEqual(EscrowHold.objects.get(quest=quest).status, EscrowStatus.HELD)

    def test_dry_run_and_the_sweep_agree_on_what_is_due(self) -> None:
        completed_quest(self.giver, make_user())
        completed_quest(self.giver, make_user(), deadline_in_hours=23)

        self.assertIn("Would release 1 quest", self.run_command("--dry-run"))
        self.assertIn("Released 1 quest", self.run_command())

    @override_settings(AUTO_RELEASE_ENABLED=False)
    def test_says_disabled_rather_than_nothing_to_release(self) -> None:
        # The two are different facts: a disabled sweep has a backlog by design,
        # and an operator reading the log must be able to tell them apart.
        completed_quest(self.giver, make_user())

        output = self.run_command()

        self.assertIn("Auto-release is disabled", output)
        self.assertIn("1 quest(s) are waiting", output)
        self.assertNotIn("Nothing to release", output)
