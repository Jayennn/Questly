"""Rating submission and reading.

The rules worth pinning down are the ones a client cannot infer from a happy
path: who may rate, what a closed window answers, and that a rating cannot be
edited by submitting twice.
"""

import uuid
from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import QuestApplication
from apps.quests.services import confirm_completion
from apps.quests.tests.helpers import fund, make_quest, make_user
from apps.ratings.models import Rating
from apps.ratings.services import read, submit
from apps.wallet.services import hold_for_quest
from config.errors import ErrorCode, ServiceError


def paid_quest(giver, adventurer, *, paid_hours_ago=0):
    """A funded quest walked to `paid` through the real service."""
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
    if paid_hours_ago:
        # Backdate after the fact so the payment itself stays on the real path.
        quest.paid_at = timezone.now() - timedelta(hours=paid_hours_ago)
        quest.save(update_fields=["paid_at"])
    return quest


class SubmitRatingTests(TestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.adventurer = make_user()
        self.quest = paid_quest(self.giver, self.adventurer)

    def test_the_giver_rates_the_adventurer(self) -> None:
        result = submit(self.giver, self.quest.id, {"score": 5, "review": "Fast."})

        self.assertEqual(result.reviewee.id, self.adventurer.id)
        self.assertEqual(result.rating.score, 5)
        self.assertEqual(result.rating.review, "Fast.")

    def test_the_adventurer_cannot_rate_the_giver(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            submit(self.adventurer, self.quest.id, {"score": 4})

        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(caught.exception.code, ErrorCode.QUEST_NOT_RATEABLE)

    def test_the_trust_score_moves_with_the_rating(self) -> None:
        before = self.adventurer.trust_score

        result = submit(self.giver, self.quest.id, {"score": 5})

        self.adventurer.refresh_from_db()
        self.assertNotEqual(str(before), str(self.adventurer.trust_score))
        self.assertEqual(
            str(self.adventurer.trust_score), str(result.state.trust.score)
        )
        # 100% rating * 0.6 + 100% completion * 0.4
        self.assertEqual(str(self.adventurer.trust_score), "100.00")

    def test_a_review_is_optional(self) -> None:
        result = submit(self.giver, self.quest.id, {"score": 3})

        self.assertEqual(result.rating.review, "")

    def test_a_review_is_trimmed(self) -> None:
        result = submit(self.giver, self.quest.id, {"score": 3, "review": "  ok  "})

        self.assertEqual(result.rating.review, "ok")

    def test_a_second_rating_by_the_same_reviewer_is_refused(self) -> None:
        submit(self.giver, self.quest.id, {"score": 5})

        with self.assertRaises(ServiceError) as caught:
            submit(self.giver, self.quest.id, {"score": 1})

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.RATING_ALREADY_EXISTS)

    def test_only_one_rating_per_quest_from_giver(self) -> None:
        submit(self.giver, self.quest.id, {"score": 5})

        with self.assertRaises(ServiceError) as caught:
            submit(self.adventurer, self.quest.id, {"score": 4})

        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(Rating.objects.filter(quest=self.quest).count(), 1)

    def test_a_non_participant_gets_not_found(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            submit(make_user(), self.quest.id, {"score": 5})

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.QUEST_NOT_FOUND)

    def test_an_unknown_quest_is_not_found(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            submit(self.giver, uuid.uuid4(), {"score": 5})

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.QUEST_NOT_FOUND)

    def test_an_unpaid_quest_cannot_be_rated(self) -> None:
        quest = make_quest(self.giver)

        with self.assertRaises(ServiceError) as caught:
            submit(self.giver, quest.id, {"score": 5})

        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(caught.exception.code, ErrorCode.QUEST_NOT_RATEABLE)

    def test_a_score_outside_one_to_five_is_refused(self) -> None:
        for score in (0, 6, -1):
            with self.subTest(score=score):
                with self.assertRaises(ServiceError) as caught:
                    submit(self.giver, self.quest.id, {"score": score})
                self.assertEqual(caught.exception.status_code, 400)
                self.assertEqual(caught.exception.code, ErrorCode.RATING_INVALID)

    def test_a_non_integer_score_is_refused(self) -> None:
        for score in ("5", 4.5, None, True):
            with self.subTest(score=score):
                with self.assertRaises(ServiceError) as caught:
                    submit(self.giver, self.quest.id, {"score": score})
                self.assertEqual(caught.exception.status_code, 400)
                self.assertEqual(caught.exception.code, ErrorCode.RATING_INVALID)

    def test_an_overlong_review_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            submit(self.giver, self.quest.id, {"score": 5, "review": "x" * 501})

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.RATING_INVALID)

    @override_settings(RATING_WINDOW_DAYS=0)
    def test_a_closed_window_answers_gone(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            submit(self.giver, self.quest.id, {"score": 5})

        self.assertEqual(caught.exception.status_code, 410)
        self.assertEqual(caught.exception.code, ErrorCode.RATING_WINDOW_CLOSED)

    def test_a_window_still_open_accepts_a_rating(self) -> None:
        quest = paid_quest(self.giver, make_user(), paid_hours_ago=71)

        result = submit(self.giver, quest.id, {"score": 5})

        self.assertIsNotNone(result.rating.id)

    def test_a_window_past_three_days_is_closed(self) -> None:
        quest = paid_quest(self.giver, make_user(), paid_hours_ago=73)

        with self.assertRaises(ServiceError) as caught:
            submit(self.giver, quest.id, {"score": 5})

        self.assertEqual(caught.exception.status_code, 410)
        self.assertEqual(caught.exception.code, ErrorCode.RATING_WINDOW_CLOSED)


class ReadRatingsTests(TestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        self.adventurer = make_user()
        self.quest = paid_quest(self.giver, self.adventurer)

    def test_the_window_is_reported_as_open(self) -> None:
        data = read(self.giver, self.quest.id)

        self.assertTrue(data["window"]["is_open"])
        self.assertFalse(data["window"]["my_rating_submitted"])
        self.assertEqual(data["results"], [])

    def test_a_submitted_rating_appears_for_both_participants(self) -> None:
        submit(self.giver, self.quest.id, {"score": 5, "review": "Great"})

        for viewer in (self.giver, self.adventurer):
            with self.subTest(viewer=viewer.email):
                data = read(viewer, self.quest.id)
                self.assertEqual(len(data["results"]), 1)
                self.assertEqual(data["results"][0]["score"], 5)

    def test_my_rating_submitted_is_per_caller(self) -> None:
        submit(self.giver, self.quest.id, {"score": 5})

        self.assertTrue(
            read(self.giver, self.quest.id)["window"]["my_rating_submitted"]
        )
        self.assertFalse(
            read(self.adventurer, self.quest.id)["window"]["my_rating_submitted"]
        )

    def test_adventurer_sees_giver_rating_in_results(self) -> None:
        submit(self.giver, self.quest.id, {"score": 5, "review": "Solid work"})

        results = read(self.adventurer, self.quest.id)["results"]

        self.assertEqual([row["score"] for row in results], [5])

    def test_an_outsider_gets_not_found(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            read(make_user(), self.quest.id)

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.QUEST_NOT_FOUND)

    def test_an_unpaid_quest_reads_as_empty_with_no_window(self) -> None:
        # Nothing can have been rated before payment, so the honest answer is an
        # empty list rather than a refusal — and the contract lists only 401,
        # 403 and 404 for this endpoint.
        quest = make_quest(self.giver)

        data = read(self.giver, quest.id)

        self.assertEqual(data["results"], [])
        self.assertIsNone(data["window"])

    def test_the_reviewer_carries_no_contact_details(self) -> None:
        submit(self.giver, self.quest.id, {"score": 5})

        reviewer = read(self.giver, self.quest.id)["results"][0]["reviewer"]

        self.assertEqual(set(reviewer), {"id", "username"})
