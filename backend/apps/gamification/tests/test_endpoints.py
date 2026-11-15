"""The gamification endpoints over HTTP.

Derived numbers are easy to get right in a service and wrong in an envelope, so
these check what a client actually receives: the strings, the block names, and
the status codes for a bad parameter.
"""

import json
from datetime import timedelta
from typing import cast

from django.http import HttpResponse
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import QuestApplication
from apps.quests.services import confirm_completion
from apps.quests.tests.helpers import QuestApiMixin, fund, make_quest, make_user
from apps.wallet.services import hold_for_quest
from config.errors import ErrorCode


def paid_quest(giver, adventurer):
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


class GamificationProfileEndpointTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user()

    def test_authentication_is_required(self) -> None:
        self.assertEqual(self.get("/api/v1/gamification/me/").status_code, 401)

    def test_a_fresh_account_reports_zero(self) -> None:
        self.authenticate(self.user)

        data = self.body(self.get("/api/v1/gamification/me/"))["data"]

        self.assertEqual(data["xp"], 0)
        self.assertEqual(data["level"], 1)
        self.assertEqual(data["trust_score"], "0.00")
        self.assertEqual(data["badges"], [])

    def test_the_components_recompute_the_score(self) -> None:
        adventurer = make_user()
        paid_quest(make_user(), adventurer)
        self.authenticate(adventurer)

        data = self.body(self.get("/api/v1/gamification/me/"))["data"]

        # One completion, no ratings yet: 0% * 0.6 + 100% * 0.4
        self.assertEqual(data["trust_score"], "40.00")
        self.assertEqual(data["completion_rate"], "100.00")
        self.assertEqual(data["completed_quests"], 1)
        self.assertEqual(data["trust_score_components"]["rating_weight"], 0.6)
        self.assertEqual(data["trust_score_components"]["completion_weight"], 0.4)

    def test_the_xp_history_names_the_quest(self) -> None:
        adventurer = make_user()
        quest = paid_quest(make_user(), adventurer)
        self.authenticate(adventurer)

        history = self.body(self.get("/api/v1/gamification/me/"))["data"]["xp_history"]

        self.assertEqual(history["results"][0]["quest_id"], str(quest.id))
        self.assertEqual(history["results"][0]["reason"], "quest_paid")
        self.assertEqual(history["results"][0]["amount"], 10)
        self.assertFalse(history["has_more"])


class LeaderboardEndpointTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user()

    def test_authentication_is_required(self) -> None:
        self.assertEqual(self.get("/api/v1/gamification/leaderboard/").status_code, 401)

    def test_the_default_is_the_current_week(self) -> None:
        self.authenticate(self.user)

        data = self.body(self.get("/api/v1/gamification/leaderboard/"))["data"]

        self.assertEqual(data["period"], "weekly")
        self.assertEqual(data["window"]["timezone"], "Asia/Jakarta")
        self.assertEqual(data["results"], [])

    def test_a_paid_quest_ranks_the_adventurer(self) -> None:
        adventurer = make_user()
        paid_quest(make_user(), adventurer)
        self.authenticate(self.user)

        rows = self.body(self.get("/api/v1/gamification/leaderboard/"))["data"][
            "results"
        ]

        self.assertEqual(rows[0]["user"]["id"], str(adventurer.id))
        self.assertEqual(rows[0]["rank"], 1)
        self.assertEqual(rows[0]["xp_earned"], 10)

    def test_the_monthly_period_is_accepted(self) -> None:
        self.authenticate(self.user)

        response = self.get("/api/v1/gamification/leaderboard/?period=monthly")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.body(response)["data"]["period"], "monthly")

    def test_an_unknown_period_is_a_validation_error(self) -> None:
        self.authenticate(self.user)

        response = self.get("/api/v1/gamification/leaderboard/?period=yearly")

        self.assertEqual(response.status_code, 400)
        body = self.body(response)["error"]
        self.assertIn("period", body["details"])
        self.assertEqual(body["code"], ErrorCode.INVALID_QUERY_PARAMETERS)

    def test_an_unsupported_metric_is_refused(self) -> None:
        self.authenticate(self.user)

        response = self.get("/api/v1/gamification/leaderboard/?metric=trust_score")

        self.assertEqual(response.status_code, 400)
        body = self.body(response)["error"]
        self.assertIn("metric", body["details"])
        self.assertEqual(body["code"], ErrorCode.INVALID_QUERY_PARAMETERS)

    def test_the_limit_is_bounded(self) -> None:
        self.authenticate(self.user)

        for value in ("0", "101", "abc", "-1"):
            with self.subTest(limit=value):
                response = self.get(f"/api/v1/gamification/leaderboard/?limit={value}")
                self.assertEqual(response.status_code, 400)
                self.assertEqual(
                    self.body(response)["error"]["code"],
                    ErrorCode.INVALID_QUERY_PARAMETERS,
                )


class PaidQuestAwardsXpTests(TestCase):
    """The payout path is the only place XP is granted, whichever trigger ran."""

    def test_confirming_awards_ten_xp_and_reports_it(self) -> None:
        giver = make_user()
        adventurer = make_user()
        paid_quest(giver, adventurer)

        adventurer.refresh_from_db()
        self.assertEqual(adventurer.experience, 10)

    def test_the_confirm_response_carries_the_split_and_the_xp(self) -> None:
        api = APIClient()
        giver = make_user()
        adventurer = make_user()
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

        login = cast(
            HttpResponse,
            api.post(
                "/api/v1/auth/login/",
                {"email": giver.email, "password": "Password123!"},
                format="json",
            ),
        )
        token = json.loads(login.content)["data"]["tokens"]["access"]
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        response = cast(
            HttpResponse,
            api.post(f"/api/v1/quests/{quest.id}/confirm/", {}, format="json"),
        )

        data = json.loads(response.content)["data"]
        self.assertEqual(data["payout"]["platform_commission"], "5000.00")
        self.assertEqual(data["payout"]["adventurer_net"], "45000.00")
        self.assertEqual(data["payout"]["payment_amount"], 50_000)
        self.assertEqual(data["gamification"]["adventurer_xp"], 10)

    def test_the_auto_release_sweep_awards_xp_too(self) -> None:
        from apps.quests.services import auto_release_quests

        giver = make_user()
        adventurer = make_user()
        fund(giver)
        quest = make_quest(giver, status=QuestStatus.COMPLETED)
        hold_for_quest(giver, quest)
        quest.completed_at = timezone.now() - timedelta(hours=25)
        quest.confirmation_deadline_at = timezone.now() - timedelta(hours=1)
        quest.save(update_fields=["completed_at", "confirmation_deadline_at"])
        QuestApplication.objects.create(
            quest=quest,
            adventurer=adventurer,
            status=ApplicationStatus.ACCEPTED,
            decided_at=timezone.now(),
        )

        auto_release_quests()

        adventurer.refresh_from_db()
        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.PAID)
        self.assertEqual(adventurer.experience, 10)
