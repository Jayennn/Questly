from django.contrib.auth.hashers import make_password
from rest_framework.test import APIClient

from apps.users.enums import AccountStatus, VerificationStatus
from apps.users.models import User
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
        )
        self.other = User.objects.create(
            username="rival",
            email="rival@questly.app",
            phone_number="+6280000000002",
            password=make_password(PASSWORD),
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

    def test_patch_updates_phone_number(self) -> None:
        response = self.patch("/api/v1/users/me/", {"phone_number": "+6280000000099"})

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone_number, "+6280000000099")

    def test_put_updates_profile(self) -> None:
        response = self.put(
            "/api/v1/users/me/",
            {"username": "hero_three", "phone_number": "+6280000000098"},
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "hero_three")
        self.assertEqual(self.user.phone_number, "+6280000000098")

    def test_update_rejects_email(self) -> None:
        response = self.patch("/api/v1/users/me/", {"email": "new@questly.app"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("email", self.body(response)["error"]["details"])
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.VALIDATION_ERROR
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "hero@questly.app")

    def test_update_rejects_duplicate_phone_number(self) -> None:
        response = self.patch(
            "/api/v1/users/me/", {"phone_number": self.other.phone_number}
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.PHONE_ALREADY_REGISTERED
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone_number, "+6280000000001")

    def test_update_rejects_malformed_phone_number(self) -> None:
        response = self.patch("/api/v1/users/me/", {"phone_number": "0812345678"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("phone_number", self.body(response)["error"]["details"])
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
            {"id", "username", "level", "trust_score", "created_at"},
        )
        self.assertNotIn("email", data)
        self.assertNotIn("phone_number", data)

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
