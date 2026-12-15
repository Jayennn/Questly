from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework.test import APIClient

from apps.quests.enums import ApplicationStatus, QuestCategory, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.users.models import User
from config.errors import ErrorCode

from .helpers import (
    BASE_LATITUDE,
    BASE_LONGITUDE,
    QuestApiMixin,
    fund,
    make_quest,
    make_user,
    publish_body,
)


class PublishQuestTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user(verified=True)
        # Publishing holds escrow, so the Quest Giver needs funds before any of
        # these tests can reach the behaviour they are named for.
        fund(self.user)
        self.authenticate(self.user)

    def test_requires_authentication(self) -> None:
        self.api.credentials()

        self.assertEqual(self.post("/api/v1/quests/", publish_body()).status_code, 401)

    def test_publishing_without_funds_is_refused(self) -> None:
        # 402, not 400: publishing with money you do not have is an unfunded
        # commitment, not a malformed request.
        broke = make_user(verified=True)
        self.authenticate(broke)

        response = self.post("/api/v1/quests/", publish_body())

        self.assertEqual(response.status_code, 402)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.INSUFFICIENT_BALANCE
        )
        self.assertEqual(Quest.objects.count(), 0)

    def test_unverified_account_cannot_publish(self) -> None:
        unverified = make_user(verified=False)
        self.authenticate(unverified)

        response = self.post("/api/v1/quests/", publish_body())

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.IDENTITY_VERIFICATION_REQUIRED,
        )
        self.assertEqual(Quest.objects.count(), 0)

    def test_publishes_an_open_quest_owned_by_the_caller(self) -> None:
        response = self.post("/api/v1/quests/", publish_body())

        self.assertEqual(response.status_code, 201)
        data = self.body(response)["data"]
        self.assertEqual(data["status"], QuestStatus.OPEN)
        self.assertEqual(data["my_role"], "quest_giver")
        self.assertEqual(data["payment_amount"], 50_000)
        self.assertEqual(data["minimum_level"], 2)

        quest = Quest.objects.get(id=data["id"])
        self.assertEqual(quest.quest_giver_id, self.user.id)

    def test_the_owner_sees_the_precise_location(self) -> None:
        response = self.post("/api/v1/quests/", publish_body())

        location = self.body(response)["data"]["location"]
        self.assertEqual(location["precision"], "precise")
        self.assertEqual(location["point"]["latitude"], str(BASE_LATITUDE))

    def test_application_count_is_zero_for_the_owner(self) -> None:
        response = self.post("/api/v1/quests/", publish_body())

        self.assertEqual(self.body(response)["data"]["application_count"], 0)

    def test_rejects_a_short_title(self) -> None:
        response = self.post("/api/v1/quests/", publish_body(title="Buy"))

        self.assertEqual(response.status_code, 400)
        self.assertIn("title", self.body(response)["error"]["details"])
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.QUEST_INVALID)

    def test_allows_blank_or_omitted_description(self) -> None:
        blank = self.post("/api/v1/quests/", publish_body(description=""))
        self.assertEqual(blank.status_code, 201)
        self.assertEqual(self.body(blank)["data"]["description"], "")

        body = publish_body()
        body.pop("description")
        omitted = self.post("/api/v1/quests/", body)
        self.assertEqual(omitted.status_code, 201)
        self.assertEqual(self.body(omitted)["data"]["description"], "")

    def test_rejects_an_overlong_description(self) -> None:
        response = self.post("/api/v1/quests/", publish_body(description="x" * 2001))

        self.assertEqual(response.status_code, 400)
        self.assertIn("description", self.body(response)["error"]["details"])
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.QUEST_INVALID)

    def test_rejects_an_unknown_category(self) -> None:
        response = self.post("/api/v1/quests/", publish_body(category="dog_walking"))

        self.assertEqual(response.status_code, 400)
        self.assertIn("category", self.body(response)["error"]["details"])
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.QUEST_INVALID)

    def test_rejects_payment_below_the_floor(self) -> None:
        response = self.post("/api/v1/quests/", publish_body(payment_amount=9_999))

        self.assertEqual(response.status_code, 400)
        self.assertIn("payment_amount", self.body(response)["error"]["details"])
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.QUEST_INVALID)

    def test_rejects_payment_above_the_ceiling(self) -> None:
        response = self.post("/api/v1/quests/", publish_body(payment_amount=5_000_001))

        self.assertEqual(response.status_code, 400)
        self.assertIn("payment_amount", self.body(response)["error"]["details"])
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.QUEST_INVALID)

    def test_rejects_a_start_by_in_the_past(self) -> None:
        now = timezone.now()
        response = self.post(
            "/api/v1/quests/",
            publish_body(
                start_by=(now - timedelta(hours=1)).isoformat(),
                expires_at=(now + timedelta(days=1)).isoformat(),
            ),
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("start_by", self.body(response)["error"]["details"])
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.QUEST_INVALID)

    def test_rejects_a_deadline_before_the_start_window(self) -> None:
        now = timezone.now()
        response = self.post(
            "/api/v1/quests/",
            publish_body(
                start_by=(now + timedelta(days=2)).isoformat(),
                expires_at=(now + timedelta(days=1)).isoformat(),
            ),
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("start_by", self.body(response)["error"]["details"])
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.QUEST_INVALID)

    def test_rejects_a_deadline_beyond_fourteen_days(self) -> None:
        now = timezone.now()
        response = self.post(
            "/api/v1/quests/",
            publish_body(
                start_by=(now + timedelta(hours=2)).isoformat(),
                expires_at=(now + timedelta(days=15)).isoformat(),
            ),
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("expires_at", self.body(response)["error"]["details"])
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.QUEST_INVALID)

    def test_rejects_coordinates_outside_the_globe(self) -> None:
        response = self.post(
            "/api/v1/quests/",
            publish_body(location={"latitude": "91", "longitude": "0"}),
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("location", self.body(response)["error"]["details"])
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.QUEST_INVALID)

    def test_rejects_a_missing_location(self) -> None:
        body = publish_body()
        del body["location"]

        response = self.post("/api/v1/quests/", body)

        self.assertEqual(response.status_code, 400)
        self.assertIn("location", self.body(response)["error"]["details"])
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.QUEST_INVALID)


class BrowseQuestTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.viewer = make_user()
        self.giver = make_user()
        self.authenticate(self.viewer)

    def guild_url(self, **params: object) -> str:
        query = "&".join(f"{k}={v}" for k, v in params.items())
        base = f"/api/v1/quests/?latitude={BASE_LATITUDE}&longitude={BASE_LONGITUDE}"
        return f"{base}&{query}" if query else base

    def test_requires_authentication(self) -> None:
        self.api.credentials()

        self.assertEqual(self.get("/api/v1/quests/").status_code, 401)

    def test_guild_requires_coordinates(self) -> None:
        response = self.get("/api/v1/quests/")

        self.assertEqual(response.status_code, 400)
        self.assertIn("latitude", self.body(response)["error"]["details"])
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.INVALID_QUERY_PARAMETERS
        )

    def test_guild_lists_open_quests_nearby(self) -> None:
        make_quest(self.giver)

        response = self.get(self.guild_url())

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["my_role"], "viewer")

    def test_guild_excludes_the_callers_own_quests(self) -> None:
        make_quest(self.viewer)

        response = self.get(self.guild_url())

        self.assertEqual(self.body(response)["data"]["count"], 0)

    def test_guild_excludes_quests_that_are_not_open(self) -> None:
        make_quest(self.giver, status=QuestStatus.APPLIED)

        response = self.get(self.guild_url())

        self.assertEqual(self.body(response)["data"]["count"], 0)

    def test_guild_excludes_expired_quests(self) -> None:
        now = timezone.now()
        # Both timestamps in the past, with the deadline still after the start
        # window, so the row satisfies the ordering constraint while being
        # genuinely past its deadline.
        make_quest(
            self.giver,
            start_by=now - timedelta(hours=2),
            expires_at=now - timedelta(hours=1),
        )

        response = self.get(self.guild_url())

        self.assertEqual(self.body(response)["data"]["count"], 0)

    def test_guild_applies_the_two_kilometre_radius(self) -> None:
        near = make_quest(self.giver, title="Near quest")
        far = make_quest(
            self.giver,
            title="Far quest",
            latitude=BASE_LATITUDE + Decimal("0.03"),
        )

        response = self.get(self.guild_url())

        ids = [row["id"] for row in self.body(response)["data"]["results"]]
        self.assertIn(str(near.id), ids)
        self.assertNotIn(str(far.id), ids)

    def test_guild_reports_distance_for_each_quest(self) -> None:
        make_quest(self.giver)

        response = self.get(self.guild_url())

        self.assertIn("distance_km", self.body(response)["data"]["results"][0])

    def test_guild_hides_the_precise_location_from_non_participants(self) -> None:
        make_quest(self.giver)

        response = self.get(self.guild_url())

        location = self.body(response)["data"]["results"][0]["location"]
        self.assertEqual(location["precision"], "fuzzy")
        self.assertNotIn("point", location)
        self.assertIn("center", location)

    def test_guild_hides_the_application_count_from_non_participants(self) -> None:
        make_quest(self.giver)

        response = self.get(self.guild_url())

        self.assertIsNone(
            self.body(response)["data"]["results"][0]["application_count"]
        )

    def test_rejects_a_radius_other_than_two_kilometres(self) -> None:
        response = self.get(self.guild_url(radius_km=5))

        self.assertEqual(response.status_code, 400)
        self.assertIn("radius_km", self.body(response)["error"]["details"])
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.INVALID_QUERY_PARAMETERS
        )

    def test_rejects_a_distance_ceiling_above_the_radius(self) -> None:
        response = self.get(self.guild_url(distance_max_km=4))

        self.assertEqual(response.status_code, 400)
        self.assertIn("distance_max_km", self.body(response)["error"]["details"])
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.INVALID_QUERY_PARAMETERS
        )

    def test_distance_ceiling_narrows_the_result(self) -> None:
        make_quest(self.giver, title="Near quest")
        make_quest(
            self.giver,
            title="Mid quest",
            latitude=BASE_LATITUDE + Decimal("0.01"),
        )

        response = self.get(self.guild_url(distance_max_km=0.6))

        self.assertEqual(self.body(response)["data"]["count"], 1)

    def test_filters_by_category(self) -> None:
        make_quest(self.giver, title="Buy quest")
        make_quest(
            self.giver,
            title="Tutor quest",
            category=QuestCategory.TUTORING,
        )

        response = self.get(self.guild_url(category="tutoring"))

        results = self.body(response)["data"]["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["category"], "tutoring")

    def test_filters_by_payment_range(self) -> None:
        make_quest(self.giver, title="Cheap", payment_amount=20_000)
        make_quest(self.giver, title="Pricey", payment_amount=90_000)

        response = self.get(self.guild_url(payment_min=50_000))

        results = self.body(response)["data"]["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["payment_amount"], 90_000)

    def test_filters_by_maximum_level(self) -> None:
        make_quest(self.giver, title="Beginner", minimum_level=1)
        make_quest(self.giver, title="Expert", minimum_level=9)

        response = self.get(self.guild_url(minimum_level_max=3))

        results = self.body(response)["data"]["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["title"], "Beginner")

    def test_rejects_an_unknown_sort_key(self) -> None:
        response = self.get(self.guild_url(sort="cheapest"))

        self.assertEqual(response.status_code, 400)
        self.assertIn("sort", self.body(response)["error"]["details"])
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.INVALID_QUERY_PARAMETERS
        )

    def test_sorts_by_distance_by_default(self) -> None:
        make_quest(
            self.giver, title="Further", latitude=BASE_LATITUDE + Decimal("0.01")
        )
        make_quest(self.giver, title="Closer")

        response = self.get(self.guild_url())

        titles = [row["title"] for row in self.body(response)["data"]["results"]]
        self.assertEqual(titles, ["Closer", "Further"])

    def test_sorts_by_payment_descending(self) -> None:
        make_quest(self.giver, title="Cheap", payment_amount=20_000)
        make_quest(self.giver, title="Pricey", payment_amount=90_000)

        response = self.get(self.guild_url(sort="-payment_amount"))

        titles = [row["title"] for row in self.body(response)["data"]["results"]]
        self.assertEqual(titles, ["Pricey", "Cheap"])

    def test_scope_mine_lists_the_callers_quests_in_every_status(self) -> None:
        make_quest(self.viewer, title="Mine open")
        make_quest(self.viewer, title="Mine applied", status=QuestStatus.APPLIED)
        make_quest(self.giver, title="Someone else's")

        response = self.get("/api/v1/quests/?scope=mine")

        data = self.body(response)["data"]
        self.assertEqual(data["count"], 2)
        self.assertEqual(
            {row["title"] for row in data["results"]},
            {"Mine open", "Mine applied"},
        )

    def test_scope_mine_can_filter_by_status(self) -> None:
        make_quest(self.viewer, title="Mine open")
        make_quest(self.viewer, title="Mine applied", status=QuestStatus.APPLIED)

        response = self.get("/api/v1/quests/?scope=mine&status=applied")

        results = self.body(response)["data"]["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["title"], "Mine applied")

    def assign(
        self,
        quest: Quest,
        adventurer: User,
        *,
        status: str = ApplicationStatus.ACCEPTED,
    ) -> QuestApplication:
        return QuestApplication.objects.create(
            quest=quest,
            adventurer=adventurer,
            status=status,
        )

    def test_scope_assigned_lists_quests_the_caller_was_accepted_for(self) -> None:
        live = make_quest(self.giver, title="Live", status=QuestStatus.IN_PROGRESS)
        self.assign(live, self.viewer)
        make_quest(self.giver, title="Unassigned")

        response = self.get("/api/v1/quests/?scope=assigned")

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["title"], "Live")
        # The caller is the accepted Adventurer, so the payload says so rather
        # than describing them as an applicant or a stranger.
        self.assertEqual(data["results"][0]["my_role"], "accepted_adventurer")

    def test_scope_assigned_keeps_finished_quests(self) -> None:
        # `accepted` survives completion and payment, so the history is not just
        # the quests still being worked on.
        for status in (QuestStatus.COMPLETED, QuestStatus.PAID):
            self.assign(make_quest(self.giver, status=status), self.viewer)

        response = self.get("/api/v1/quests/?scope=assigned")

        self.assertEqual(self.body(response)["data"]["count"], 2)

    def test_scope_assigned_excludes_another_adventurers_assignment(self) -> None:
        quest = make_quest(self.giver, status=QuestStatus.IN_PROGRESS)
        self.assign(quest, make_user())

        response = self.get("/api/v1/quests/?scope=assigned")

        self.assertEqual(self.body(response)["data"]["count"], 0)

    def test_scope_assigned_includes_pending_and_excludes_closed_applications(
        self,
    ) -> None:
        # Pending (`applied`) applications are visible in the Adventurer's list
        # so they can track or withdraw them; ended applications are excluded.
        pending = make_quest(self.giver, status=QuestStatus.APPLIED, title="Pending")
        self.assign(pending, self.viewer, status=ApplicationStatus.APPLIED)
        for status in (
            ApplicationStatus.REJECTED,
            ApplicationStatus.WITHDRAWN,
            ApplicationStatus.WITHDRAWN_PENDING,
            ApplicationStatus.TIMED_OUT,
        ):
            self.assign(make_quest(self.giver), self.viewer, status=status)

        response = self.get("/api/v1/quests/?scope=assigned")

        data = self.body(response)["data"]
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["id"], str(pending.id))

    def test_scope_assigned_can_filter_by_status(self) -> None:
        self.assign(make_quest(self.giver, status=QuestStatus.IN_PROGRESS), self.viewer)
        paid = make_quest(self.giver, status=QuestStatus.PAID)
        self.assign(paid, self.viewer)

        response = self.get("/api/v1/quests/?scope=assigned&status=paid")

        results = self.body(response)["data"]["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["id"], str(paid.id))

    def test_scope_assigned_needs_no_coordinates(self) -> None:
        # Unlike the Guild, the caller's own listings have no radius to measure
        # from, so a request without a position is valid.
        self.assign(make_quest(self.giver), self.viewer)

        response = self.get("/api/v1/quests/?scope=assigned")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("distance_km", self.body(response)["data"]["results"][0])

    def test_rejects_an_unknown_scope(self) -> None:
        response = self.get("/api/v1/quests/?scope=everyone")

        self.assertEqual(response.status_code, 400)
        self.assertIn("scope", self.body(response)["error"]["details"])
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.INVALID_QUERY_PARAMETERS
        )

    def test_paginates(self) -> None:
        for index in range(3):
            make_quest(self.giver, title=f"Quest {index}")

        response = self.get(self.guild_url(page_size=2))

        data = self.body(response)["data"]
        self.assertEqual(data["count"], 3)
        self.assertEqual(len(data["results"]), 2)

    def test_page_past_the_end_returns_no_rows_rather_than_an_error(self) -> None:
        make_quest(self.giver)

        response = self.get(self.guild_url(page=9))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.body(response)["data"]["results"], [])


class ReadQuestTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.viewer = make_user()
        self.giver = make_user()
        self.quest = make_quest(self.giver)

    def test_requires_authentication(self) -> None:
        self.assertEqual(self.get(f"/api/v1/quests/{self.quest.id}/").status_code, 401)

    def test_a_participant_sees_the_precise_location(self) -> None:
        self.authenticate(self.giver)

        response = self.get(f"/api/v1/quests/{self.quest.id}/")

        self.assertEqual(response.status_code, 200)
        location = self.body(response)["data"]["location"]
        self.assertEqual(location["precision"], "precise")
        self.assertEqual(location["point"]["longitude"], str(BASE_LONGITUDE))

    def test_a_non_participant_sees_only_the_fuzzy_area(self) -> None:
        self.authenticate(self.viewer)

        response = self.get(f"/api/v1/quests/{self.quest.id}/")

        self.assertEqual(response.status_code, 200)
        location = self.body(response)["data"]["location"]
        self.assertEqual(location["precision"], "fuzzy")
        self.assertNotIn("point", location)
        # The reported centre is a rounding of the true point, never the point.
        self.assertNotEqual(location["center"]["latitude"], str(BASE_LATITUDE))

    def test_a_non_participant_cannot_read_a_quest_that_is_not_open(self) -> None:
        self.quest.status = QuestStatus.APPLIED
        self.quest.save()
        self.authenticate(self.viewer)

        response = self.get(f"/api/v1/quests/{self.quest.id}/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_FOUND
        )

    def test_the_owner_can_read_their_own_quest_in_any_status(self) -> None:
        self.quest.status = QuestStatus.APPLIED
        self.quest.save()
        self.authenticate(self.giver)

        self.assertEqual(self.get(f"/api/v1/quests/{self.quest.id}/").status_code, 200)

    def test_an_unknown_quest_is_not_found(self) -> None:
        self.authenticate(self.viewer)

        response = self.get("/api/v1/quests/00000000-0000-4000-8000-000000000000/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_FOUND
        )
