from django.contrib.auth.hashers import make_password
from rest_framework.test import APIClient

from apps.users.models import User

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
        response = self.get("/api/users/me/")

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["id"], str(self.user.id))
        self.assertEqual(data["email"], "hero@questly.app")
        self.assertEqual(data["phone_number"], "+6280000000001")

    def test_me_requires_authentication(self) -> None:
        self.api.credentials()

        self.assertEqual(self.get("/api/users/me/").status_code, 401)

    def test_patch_updates_username(self) -> None:
        response = self.patch("/api/users/me/", {"username": "hero_two"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.body(response)["data"]["username"], "hero_two")
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "hero_two")

    def test_patch_updates_phone_number(self) -> None:
        response = self.patch("/api/users/me/", {"phone_number": "+6280000000099"})

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone_number, "+6280000000099")

    def test_put_updates_profile(self) -> None:
        response = self.put(
            "/api/users/me/",
            {"username": "hero_three", "phone_number": "+6280000000098"},
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "hero_three")
        self.assertEqual(self.user.phone_number, "+6280000000098")

    def test_update_rejects_email(self) -> None:
        response = self.patch("/api/users/me/", {"email": "new@questly.app"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("email", self.body(response)["errors"])
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "hero@questly.app")

    def test_update_rejects_duplicate_phone_number(self) -> None:
        response = self.patch(
            "/api/users/me/", {"phone_number": self.other.phone_number}
        )

        self.assertEqual(response.status_code, 409)
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone_number, "+6280000000001")

    def test_update_rejects_malformed_phone_number(self) -> None:
        response = self.patch("/api/users/me/", {"phone_number": "0812345678"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("phone_number", self.body(response)["errors"])

    def test_update_rejects_too_short_username(self) -> None:
        response = self.patch("/api/users/me/", {"username": "x"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("username", self.body(response)["errors"])

    def test_public_profile_hides_private_fields(self) -> None:
        response = self.get(f"/api/users/{self.other.id}/")

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(
            set(data),
            {"id", "username", "level", "trust_score", "created_at"},
        )
        self.assertNotIn("email", data)
        self.assertNotIn("phone_number", data)

    def test_public_profile_of_self_is_not_found(self) -> None:
        response = self.get(f"/api/users/{self.user.id}/")

        self.assertEqual(response.status_code, 404)

    def test_public_profile_unknown_id_is_not_found(self) -> None:
        response = self.get("/api/users/00000000-0000-4000-8000-000000000000/")

        self.assertEqual(response.status_code, 404)

    def test_user_list_endpoint_is_gone(self) -> None:
        self.assertEqual(self.get("/api/users/").status_code, 404)
