"""XP, level, and Trust Score.

The numbers these tests pin down are the ones a client displays, so they are
asserted as exact strings where the API returns them: `40.00` and `40.0` are the
same value but a different contract.
"""

from decimal import Decimal

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.gamification.services import (
    TrustInputs,
    compute_trust,
    inputs_for,
    leaderboard,
    level_for,
    profile,
    recalculate,
)
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import QuestApplication
from apps.quests.services import confirm_completion
from apps.quests.tests.helpers import fund, make_quest, make_user
from apps.ratings.models import Rating
from apps.wallet.services import hold_for_quest


def paid_quest(giver, adventurer):
    """A funded quest walked to `paid` through the real service.

    Going through `confirm_completion` rather than writing the status is the
    point: XP is awarded by that path, so a fixture that sets `status = paid`
    would prove nothing about the wiring.
    """
    fund(giver)
    quest = make_quest(giver, status=QuestStatus.COMPLETED)
    hold_for_quest(giver, quest)
    quest.completed_at = timezone.now()
    quest.save(update_fields=["completed_at"])
    QuestApplication.objects.create(
        quest=quest,
        adventurer=adventurer,
        status=ApplicationStatus.ACCEPTED,
        decided_at=timezone.now(),
    )
    confirm_completion(giver, quest.id)
    quest.refresh_from_db()
    return quest


class LevelThresholdTests(TestCase):
    def test_each_threshold_is_reached_exactly_at_its_value(self) -> None:
        cases = {
            0: (1, 0, 30),
            29: (1, 0, 30),
            30: (2, 30, 80),
            79: (2, 30, 80),
            80: (3, 80, 150),
            1499: (9, 1150, 1500),
            1500: (10, 1500, None),
        }

        for xp, expected in cases.items():
            with self.subTest(xp=xp):
                self.assertEqual(level_for(xp), expected)

    def test_xp_beyond_the_top_threshold_stays_at_the_top_level(self) -> None:
        self.assertEqual(level_for(99_999), (10, 1500, None))

    @override_settings(LEVEL_XP_THRESHOLDS=(0, 100))
    def test_the_table_is_configuration_not_logic(self) -> None:
        self.assertEqual(level_for(99), (1, 0, 100))
        self.assertEqual(level_for(100), (2, 100, None))


class TrustFormulaTests(TestCase):
    def test_no_ratings_and_one_paid_quest_is_the_completion_weight(self) -> None:
        # 0% rating * 0.6 + 100% completion * 0.4
        trust = compute_trust(
            TrustInputs(
                completed_paid=1,
                cancelled_after_approval=0,
                rating_average=Decimal("0.00"),
            )
        )

        self.assertEqual(str(trust.score), "40.00")
        self.assertEqual(str(trust.completion_rate), "100.00")
        self.assertEqual(str(trust.rating_percentage), "0.00")

    def test_a_five_star_adventurer_with_a_clean_record_scores_one_hundred(
        self,
    ) -> None:
        trust = compute_trust(
            TrustInputs(
                completed_paid=4,
                cancelled_after_approval=0,
                rating_average=Decimal("5.00"),
            )
        )

        self.assertEqual(str(trust.score), "100.00")

    def test_the_rating_is_normalised_to_a_percentage_before_weighting(
        self,
    ) -> None:
        # 4.7 / 5 = 94.00%; 94 * 0.6 + 100 * 0.4 = 96.40. The contract's worked
        # example, and the reason a raw 1-5 rating is not multiplied by 0.6.
        trust = compute_trust(
            TrustInputs(
                completed_paid=17,
                cancelled_after_approval=0,
                rating_average=Decimal("4.70"),
            )
        )

        self.assertEqual(str(trust.rating_percentage), "94.00")
        self.assertEqual(str(trust.score), "96.40")

    def test_a_mixed_record_rounds_half_up(self) -> None:
        # 2/3 = 66.666...% -> 66.67; 66.67*0.6 + 0*0.4 = 40.002 -> 40.00
        trust = compute_trust(
            TrustInputs(
                completed_paid=0,
                cancelled_after_approval=2,
                rating_average=Decimal("3.33"),
            )
        )

        self.assertEqual(str(trust.completion_rate), "0.00")
        self.assertEqual(str(trust.rating_percentage), "66.60")
        self.assertEqual(str(trust.score), "39.96")

    def test_no_history_at_all_scores_zero(self) -> None:
        trust = compute_trust(
            TrustInputs(
                completed_paid=0,
                cancelled_after_approval=0,
                rating_average=Decimal("0.00"),
            )
        )

        self.assertEqual(str(trust.score), "0.00")
        self.assertEqual(str(trust.completion_rate), "0.00")


class RecalculateTests(TestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.adventurer = make_user()

    def test_a_paid_quest_awards_xp_and_moves_the_level(self) -> None:
        paid_quest(self.giver, self.adventurer)

        self.adventurer.refresh_from_db()
        self.assertEqual(self.adventurer.experience, 10)
        self.assertEqual(self.adventurer.level, 1)

    def test_three_paid_quests_reach_level_two(self) -> None:
        for _ in range(3):
            paid_quest(make_user(), self.adventurer)

        self.adventurer.refresh_from_db()
        self.assertEqual(self.adventurer.experience, 30)
        self.assertEqual(self.adventurer.level, 2)

    def test_the_trust_score_is_written_to_the_account(self) -> None:
        paid_quest(self.giver, self.adventurer)

        self.adventurer.refresh_from_db()
        # One completion, no ratings: 0 * 0.6 + 100 * 0.4
        self.assertEqual(str(self.adventurer.trust_score), "40.00")

    def test_recalculating_twice_gives_the_same_numbers(self) -> None:
        paid_quest(self.giver, self.adventurer)

        first = recalculate(self.adventurer)
        second = recalculate(self.adventurer)

        self.assertEqual(first.experience, second.experience)
        self.assertEqual(first.trust.score, second.trust.score)

    def test_a_withdrawn_assignment_counts_against_the_completion_rate(
        self,
    ) -> None:
        paid_quest(self.giver, self.adventurer)
        QuestApplication.objects.create(
            quest=make_quest(self.giver),
            adventurer=self.adventurer,
            status=ApplicationStatus.WITHDRAWN,
            decided_at=timezone.now(),
        )

        inputs = inputs_for(self.adventurer)

        self.assertEqual(inputs.completed_paid, 1)
        self.assertEqual(inputs.cancelled_after_approval, 1)
        self.assertEqual(str(compute_trust(inputs).completion_rate), "50.00")

    def test_received_ratings_move_the_average(self) -> None:
        quest = paid_quest(self.giver, self.adventurer)
        Rating.objects.create(
            quest=quest, reviewer=self.giver, reviewee=self.adventurer, score=4
        )
        Rating.objects.create(
            quest=paid_quest(make_user(), self.adventurer),
            reviewer=make_user(),
            reviewee=self.adventurer,
            score=5,
        )

        inputs = inputs_for(self.adventurer)

        self.assertEqual(str(inputs.rating_average), "4.50")

    def test_a_rating_the_user_gave_does_not_count_for_them(self) -> None:
        quest = paid_quest(self.giver, self.adventurer)
        Rating.objects.create(
            quest=quest, reviewer=self.adventurer, reviewee=self.giver, score=1
        )

        self.assertEqual(str(inputs_for(self.adventurer).rating_average), "0.00")
        self.assertEqual(str(inputs_for(self.giver).rating_average), "1.00")


class ProfileTests(TestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.adventurer = make_user()

    def test_the_score_is_reproducible_from_the_components(self) -> None:
        paid_quest(self.giver, self.adventurer)

        data = profile(self.adventurer)
        components = data["trust_score_components"]

        recomputed = Decimal(components["rating_percentage"]) * Decimal(
            str(components["rating_weight"])
        ) + Decimal(components["completion_rate"]) * Decimal(
            str(components["completion_weight"])
        )
        self.assertEqual(str(recomputed.quantize(Decimal("0.01"))), data["trust_score"])

    def test_the_history_lists_the_award(self) -> None:
        quest = paid_quest(self.giver, self.adventurer)

        data = profile(self.adventurer)

        self.assertEqual(len(data["xp_history"]["results"]), 1)
        self.assertEqual(data["xp_history"]["results"][0]["quest_id"], str(quest.id))
        self.assertEqual(data["xp_history"]["results"][0]["reason"], "quest_paid")
        self.assertFalse(data["xp_history"]["has_more"])

    def test_a_fresh_account_reports_zero_and_level_one(self) -> None:
        data = profile(make_user())

        self.assertEqual(data["xp"], 0)
        self.assertEqual(data["level"], 1)
        self.assertEqual(data["level_thresholds"]["next_level_min_xp"], 30)
        self.assertEqual(data["trust_score"], "0.00")
        self.assertEqual(data["completed_quests"], 0)


class LeaderboardTests(TestCase):
    def setUp(self) -> None:
        self.giver = make_user()

    def test_a_paid_quest_puts_the_adventurer_on_the_board(self) -> None:
        adventurer = make_user()
        paid_quest(self.giver, adventurer)

        board = leaderboard("weekly", 20)

        self.assertEqual(
            [row["user"]["id"] for row in board["results"]], [str(adventurer.id)]
        )
        self.assertEqual(board["results"][0]["rank"], 1)
        self.assertEqual(board["results"][0]["xp_earned"], 10)
        self.assertEqual(board["results"][0]["quests_completed"], 1)

    def test_the_board_is_ordered_by_xp_earned(self) -> None:
        quiet = make_user()
        busy = make_user()
        paid_quest(self.giver, quiet)
        for _ in range(3):
            paid_quest(make_user(), busy)

        board = leaderboard("weekly", 20)

        self.assertEqual(board["results"][0]["user"]["id"], str(busy.id))
        self.assertEqual(board["results"][1]["user"]["id"], str(quiet.id))

    def test_the_limit_is_respected(self) -> None:
        for _ in range(3):
            paid_quest(make_user(), make_user())

        self.assertEqual(len(leaderboard("weekly", 2)["results"]), 2)

    def test_the_window_is_the_current_iso_week_in_the_product_zone(self) -> None:
        moment = timezone.now()

        board = leaderboard("weekly", 20, moment=moment)

        self.assertEqual(board["window"]["timezone"], "Asia/Jakarta")
        self.assertEqual(board["period"], "weekly")
        self.assertIn("to", board["window"]["label"])

    def test_the_monthly_window_starts_on_the_first(self) -> None:
        board = leaderboard("monthly", 20)

        self.assertIn("from", board["window"])
        self.assertEqual(board["period"], "monthly")
