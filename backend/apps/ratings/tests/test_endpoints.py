"""The rating endpoints over HTTP.

The service tests prove the rules; these prove the wiring — the routes, the
status codes, and the envelope a client actually receives.
"""

import uuid
from datetime import timedelta

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import QuestApplication
from apps.quests.services import confirm_completion
from apps.quests.tests.helpers import QuestApiMixin, fund, make_quest, make_user
from apps.wallet.services import hold_for_quest
from config.errors import ErrorCode


def paid_quest(giver, adventurer, *, paid_hours_ago=0):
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
        quest.paid_at = timezone.now() - timedelta(hours=paid_hours_ago)
        quest.save(update_fields=["paid_at"])
    return quest


class SubmitRatingEndpointTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.adventurer = make_user()
        self.quest = paid_quest(self.giver, self.adventurer)

    def rate(self, body=None, *, quest_id=None):
        return self.post(
            f"/api/v1/quests/{quest_id or self.quest.id}/rating/",
            body if body is not None else {"score": 5},
        )

    def test_the_giver_rates_the_adventurer(self) -> None:
        self.authenticate(self.giver)

        response = self.rate({"score": 5, "review": "Great"})

        self.assertEqual(response.status_code, 201)
        data = self.body(response)["data"]
        self.assertEqual(data["rating"]["score"], 5)
        self.assertEqual(data["reviewee"]["id"], str(self.adventurer.id))
        self.assertTrue(data["window"]["rating_submitted"])

    def test_the_trust_score_before_and_after_are_both_reported(self) -> None:
        self.authenticate(self.giver)

        data = self.body(self.rate({"score": 5}))["data"]

        self.assertEqual(data["reviewee"]["trust_score_before"], "40.00")
        self.assertEqual(data["reviewee"]["trust_score_after"], "100.00")

    def test_the_adventurer_cannot_rate_the_giver(self) -> None:
        self.authenticate(self.adventurer)

        response = self.rate({"score": 4})

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_RATEABLE
        )

    def test_an_outsider_is_not_found(self) -> None:
        self.authenticate(make_user())

        response = self.rate()

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_FOUND
        )

    def test_an_unpaid_quest_is_not_open_for_rating(self) -> None:
        quest = make_quest(self.giver)
        self.authenticate(self.giver)

        response = self.rate(quest_id=quest.id)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_RATEABLE
        )

    def test_a_duplicate_rating_is_a_conflict(self) -> None:
        self.authenticate(self.giver)
        self.rate()

        response = self.rate({"score": 1})

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.RATING_ALREADY_EXISTS
        )

    def test_a_bad_score_is_a_validation_error(self) -> None:
        self.authenticate(self.giver)

        response = self.rate({"score": 9})

        self.assertEqual(response.status_code, 400)
        self.assertIn("score", self.body(response)["error"]["details"])
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.RATING_INVALID)

    def test_an_overlong_review_is_a_validation_error(self) -> None:
        self.authenticate(self.giver)

        response = self.rate({"score": 5, "review": "x" * 501})

        self.assertEqual(response.status_code, 400)
        self.assertIn("review", self.body(response)["error"]["details"])
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.RATING_INVALID)

    @override_settings(RATING_WINDOW_DAYS=0)
    def test_a_closed_window_answers_gone(self) -> None:
        self.authenticate(self.giver)

        response = self.rate()

        self.assertEqual(response.status_code, 410)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.RATING_WINDOW_CLOSED
        )

    def test_authentication_is_required(self) -> None:
        self.assertEqual(self.rate().status_code, 401)

    def test_an_unknown_quest_is_not_found(self) -> None:
        self.authenticate(self.giver)

        response = self.rate(quest_id=uuid.uuid4())

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_FOUND
        )


class ReadRatingsEndpointTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.adventurer = make_user()
        self.quest = paid_quest(self.giver, self.adventurer)

    def read(self, *, quest_id=None):
        return self.get(f"/api/v1/quests/{quest_id or self.quest.id}/ratings/")

    def test_a_participant_reads_an_empty_list_before_any_rating(self) -> None:
        self.authenticate(self.adventurer)

        response = self.read()

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["results"], [])
        self.assertFalse(data["window"]["my_rating_submitted"])
        self.assertTrue(data["window"]["is_open"])

    def test_adventurer_reads_the_rating_from_the_giver(self) -> None:
        self.authenticate(self.giver)
        self.post(f"/api/v1/quests/{self.quest.id}/rating/", {"score": 5})
        self.authenticate(self.adventurer)

        data = self.body(self.read())["data"]

        self.assertEqual([row["score"] for row in data["results"]], [5])
        self.assertFalse(data["window"]["my_rating_submitted"])

    def test_the_reviewer_carries_no_contact_details(self) -> None:
        self.authenticate(self.giver)
        self.post(f"/api/v1/quests/{self.quest.id}/rating/", {"score": 5})

        reviewer = self.body(self.read())["data"]["results"][0]["reviewer"]

        self.assertEqual(set(reviewer), {"id", "username"})

    def test_an_outsider_is_not_found(self) -> None:
        self.authenticate(make_user())

        response = self.read()

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_FOUND
        )

    def test_an_unpaid_quest_reads_as_empty(self) -> None:
        quest = make_quest(self.giver)
        self.authenticate(self.giver)

        response = self.read(quest_id=quest.id)

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["results"], [])
        self.assertIsNone(data["window"])

    def test_authentication_is_required(self) -> None:
        self.assertEqual(self.read().status_code, 401)
