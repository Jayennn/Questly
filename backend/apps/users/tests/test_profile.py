from django.contrib.auth.hashers import make_password
from django.utils import timezone
from rest_framework.test import APIClient

from apps.users.enums import (
    AccountStatus,
    VerificationDecision,
    VerificationStatus,
)
from apps.users.models import User, VerificationSubmission
from config.errors import ErrorCode

from .helpers import PASSWORD, ApiTestMixin


class ProfileTests(ApiTestMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = User.objects.create(
            username="hero",
            email="hero@questly.app",
            phone_number="+6280000000001",
            password=make_password(PASSWORD),
            is_email_verified=True,
        )
        self.other = User.objects.create(
            username="rival",
            email="rival@questly.app",
            phone_number="+6280000000002",
            password=make_password(PASSWORD),
            is_email_verified=True,
        )
        self.use(self.login())

    def test_me_returns_own_profile(self) -> None:
        response = self.get("/api/v1/users/me/")

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["id"], str(self.user.id))
        self.assertEqual(data["email"], "hero@questly.app")
        self.assertEqual(data["phone_number"], "+6280000000001")

    def test_me_requires_authentication(self) -> None:
        self.api.credentials()

        self.assertEqual(self.get("/api/v1/users/me/").status_code, 401)

    def test_patch_updates_username(self) -> None:
        response = self.patch("/api/v1/users/me/", {"username": "hero_two"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.body(response)["data"]["username"], "hero_two")
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "hero_two")

    def test_phone_number_is_read_only(self) -> None:
        # Changing the login/contact number without a verification step is an
        # account takeover path, and no SMS provider exists to run one.
        response = self.patch("/api/v1/users/me/", {"phone_number": "+6280000000099"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("phone_number", self.body(response)["error"]["details"])
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone_number, "+6280000000001")

    def test_patch_updates_bio_and_social(self) -> None:
        response = self.patch(
            "/api/v1/users/me/",
            {"bio": "Delivers parcels across Balikpapan.", "social_media": "@hero"},
        )

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["bio"], "Delivers parcels across Balikpapan.")
        self.assertEqual(data["social_media"], "@hero")
        self.user.refresh_from_db()
        self.assertEqual(self.user.social_media, "@hero")

    def test_patch_can_clear_bio_and_social(self) -> None:
        self.patch("/api/v1/users/me/", {"bio": "Old bio", "social_media": "@old"})

        response = self.patch("/api/v1/users/me/", {"bio": "", "social_media": ""})

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["bio"], "")
        self.assertEqual(data["social_media"], "")

    def test_put_updates_profile(self) -> None:
        response = self.put(
            "/api/v1/users/me/",
            {"username": "hero_three", "bio": "Third name, same person."},
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "hero_three")
        self.assertEqual(self.user.bio, "Third name, same person.")

    def test_update_rejects_a_taken_username_regardless_of_case(self) -> None:
        response = self.patch("/api/v1/users/me/", {"username": "RIVAL"})

        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.USERNAME_TAKEN)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "hero")

    def test_update_allows_keeping_the_same_username(self) -> None:
        response = self.patch("/api/v1/users/me/", {"username": "HERO"})

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "HERO")

    def test_update_rejects_email(self) -> None:
        response = self.patch("/api/v1/users/me/", {"email": "new@questly.app"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("email", self.body(response)["error"]["details"])
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.VALIDATION_ERROR
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "hero@questly.app")

    def test_update_rejects_the_legal_name(self) -> None:
        response = self.patch("/api/v1/users/me/", {"full_name": "Someone Else"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("full_name", self.body(response)["error"]["details"])
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.VALIDATION_ERROR
        )

    def test_update_rejects_too_short_username(self) -> None:
        response = self.patch("/api/v1/users/me/", {"username": "x"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("username", self.body(response)["error"]["details"])
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.VALIDATION_ERROR
        )

    def test_public_profile_hides_private_fields(self) -> None:
        response = self.get(f"/api/v1/users/{self.other.id}/")

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(
            set(data),
            {
                "id",
                "username",
                "photo_url",
                "bio",
                "social_media",
                "level",
                "trust_score",
                "is_verified",
                "average_rating",
                "reviews_count",
                "completed_quests_count",
                "completion_rate",
                "top_category",
                "work_history",
                "reviews",
                "created_at",
            },
        )
        self.assertNotIn("email", data)
        self.assertNotIn("phone_number", data)
        self.assertNotIn("full_name", data)
        self.assertNotIn("verification_status", data)
        self.assertNotIn("account_status", data)

    def test_public_profile_carries_the_public_half(self) -> None:
        self.other.bio = "Runs errands on weekends."
        self.other.social_media = "@rival"
        self.other.save(update_fields=["bio", "social_media"])

        data = self.body(self.get(f"/api/v1/users/{self.other.id}/"))["data"]

        self.assertEqual(data["bio"], "Runs errands on weekends.")
        self.assertEqual(data["social_media"], "@rival")
        self.assertIsNone(data["photo_url"])

    def test_public_profile_includes_trust_metrics_work_history_and_reviews(
        self,
    ) -> None:
        from datetime import timedelta
        from decimal import Decimal

        from apps.quests.enums import ApplicationStatus, QuestCategory, QuestStatus
        from apps.quests.models import Quest, QuestApplication
        from apps.ratings.models import Rating

        now = timezone.now()
        quest = Quest.objects.create(
            quest_giver=self.user,
            title="Antar Dokumen Penting",
            description="Kirim ke kantor cabang.",
            category=QuestCategory.DELIVER_OR_COLLECT,
            status=QuestStatus.PAID,
            latitude=Decimal("-1.143425"),
            longitude=Decimal("116.869544"),
            payment_amount=50_000,
            minimum_level=1,
            start_by=now + timedelta(hours=2),
            expires_at=now + timedelta(hours=24),
        )
        QuestApplication.objects.create(
            quest=quest,
            adventurer=self.other,
            status=ApplicationStatus.ACCEPTED,
            message="Siap antar kak.",
        )
        Rating.objects.create(
            quest=quest,
            reviewer=self.user,
            reviewee=self.other,
            score=5,
            review="Cepat, rapi, dan komunikatif!",
        )

        data = self.body(self.get(f"/api/v1/users/{self.other.id}/"))["data"]

        self.assertEqual(data["completed_quests_count"], 1)
        self.assertEqual(data["completion_rate"], "100.00")
        self.assertEqual(data["average_rating"], "5.00")
        self.assertEqual(data["reviews_count"], 1)
        self.assertEqual(data["top_category"], QuestCategory.DELIVER_OR_COLLECT)
        self.assertEqual(len(data["work_history"]), 1)
        self.assertEqual(data["work_history"][0]["title"], "Antar Dokumen Penting")
        self.assertEqual(len(data["reviews"]), 1)
        self.assertEqual(data["reviews"][0]["score"], 5)
        self.assertEqual(data["reviews"][0]["review"], "Cepat, rapi, dan komunikatif!")
        self.assertEqual(data["reviews"][0]["reviewer"]["username"], self.user.username)

    def test_full_name_comes_from_the_approved_identity(self) -> None:
        VerificationSubmission.objects.create(
            user=self.user,
            legal_name="Rani Puspita",
            id_number="3273010101010001",
            status=VerificationDecision.APPROVED,
            reviewed_at=timezone.now(),
        )

        data = self.body(self.get("/api/v1/users/me/"))["data"]

        self.assertEqual(data["full_name"], "Rani Puspita")

    def test_full_name_is_null_without_an_approved_identity(self) -> None:
        VerificationSubmission.objects.create(
            user=self.user,
            legal_name="Rani Puspita",
            id_number="3273010101010001",
            status=VerificationDecision.REJECTED,
        )

        data = self.body(self.get("/api/v1/users/me/"))["data"]

        self.assertIsNone(data["full_name"])

    def test_photo_url_is_null_without_an_avatar(self) -> None:
        data = self.body(self.get("/api/v1/users/me/"))["data"]

        self.assertIsNone(data["photo_url"])

    def test_public_profile_of_self_is_not_found(self) -> None:
        response = self.get(f"/api/v1/users/{self.user.id}/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.PROFILE_NOT_PUBLIC
        )

    def test_public_profile_unknown_id_is_not_found(self) -> None:
        response = self.get("/api/v1/users/00000000-0000-4000-8000-000000000000/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.USER_NOT_FOUND)

    def test_list_requires_authentication(self) -> None:
        self.api.credentials()

        self.assertEqual(self.get("/api/v1/users/").status_code, 401)

    def test_list_returns_every_account_with_a_count(self) -> None:
        response = self.get("/api/v1/users/")

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["count"], 2)
        self.assertEqual(len(data["results"]), 2)
        self.assertEqual(data["page"], 1)

    def test_list_does_not_expose_other_accounts_contacts(self) -> None:
        """The list is reachable by any account, so it must not carry PII.

        Email and phone number are how an attacker turns "a list of usernames"
        into a harvestable contact book. Another user's contact details are not
        needed to see that they exist.
        """
        response = self.get("/api/v1/users/")

        for row in self.body(response)["data"]["results"]:
            self.assertNotIn("email", row)
            self.assertNotIn("phone_number", row)

    def test_the_listed_row_still_identifies_the_account(self) -> None:
        """Removing PII must not remove the fields a client renders."""
        response = self.get("/api/v1/users/")

        rows = self.body(response)["data"]["results"]
        self.assertEqual({row["username"] for row in rows}, {"hero", "rival"})
        for row in rows:
            self.assertIn("id", row)
            self.assertIn("level", row)

    def test_list_never_exposes_the_password_hash(self) -> None:
        response = self.get("/api/v1/users/")

        for row in self.body(response)["data"]["results"]:
            self.assertNotIn("password", row)

    def test_list_filters_by_verification_status(self) -> None:
        self.other.verification_status = VerificationStatus.VERIFIED
        self.other.save()

        response = self.get("/api/v1/users/?verification_status=verified")

        data = self.body(response)["data"]
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["id"], str(self.other.id))

    def test_list_filters_by_account_status(self) -> None:
        self.other.account_status = AccountStatus.BANNED
        self.other.save()

        response = self.get("/api/v1/users/?account_status=banned")

        data = self.body(response)["data"]
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["id"], str(self.other.id))

    def test_list_search_matches_username_and_email(self) -> None:
        by_username = self.get("/api/v1/users/?search=rival")
        by_email = self.get("/api/v1/users/?search=hero@questly.app")

        self.assertEqual(self.body(by_username)["data"]["count"], 1)
        self.assertEqual(self.body(by_email)["data"]["count"], 1)
        self.assertEqual(
            self.body(by_email)["data"]["results"][0]["id"], str(self.user.id)
        )

    def test_list_paginates(self) -> None:
        response = self.get("/api/v1/users/?page_size=1")

        data = self.body(response)["data"]
        self.assertEqual(data["count"], 2)
        self.assertEqual(len(data["results"]), 1)
        self.assertEqual(data["page_size"], 1)

        second = self.body(self.get("/api/v1/users/?page_size=1&page=2"))["data"]
        self.assertEqual(second["page"], 2)
        self.assertNotEqual(second["results"][0]["id"], data["results"][0]["id"])

    def test_list_rejects_an_unknown_status_filter(self) -> None:
        response = self.get("/api/v1/users/?verification_status=bogus")

        self.assertEqual(response.status_code, 400)
        self.assertIn("verification_status", self.body(response)["error"]["details"])
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.INVALID_QUERY_PARAMETERS
        )

    def test_list_rejects_a_page_past_the_end(self) -> None:
        response = self.get("/api/v1/users/?page=99")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.PAGE_OUT_OF_RANGE
        )
