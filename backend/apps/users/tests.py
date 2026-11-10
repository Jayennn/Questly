import json
from typing import Any, cast

from django.contrib.auth.hashers import make_password
from django.http import HttpResponse
from django.test import TestCase
from rest_framework.test import APIClient

from apps.users.enums import AccountStatus
from apps.users.models import User

PASSWORD = "Password123!"


class ApiTestMixin(TestCase):
    """Typed helpers over APIClient.

    rest_framework ships no type stubs, so APIClient methods resolve to a union
    that includes the RequestFactory return type; these casts keep the tests
    type-checkable.
    """

    api: APIClient
    user: User

    def post(self, path: str, data: dict[str, Any]) -> HttpResponse:
        return cast(HttpResponse, self.api.post(path, data, format="json"))

    def put(self, path: str, data: dict[str, Any]) -> HttpResponse:
        return cast(HttpResponse, self.api.put(path, data, format="json"))

    def patch(self, path: str, data: dict[str, Any]) -> HttpResponse:
        return cast(HttpResponse, self.api.patch(path, data, format="json"))

    def get(self, path: str) -> HttpResponse:
        return cast(HttpResponse, self.api.get(path))

    def body(self, response: HttpResponse) -> dict[str, Any]:
        return cast(dict[str, Any], json.loads(response.content))

    def login(self, email: str | None = None) -> dict[str, str]:
        response = self.post(
            "/api/auth/login/",
            {"email": email or self.user.email, "password": PASSWORD},
        )
        self.assertEqual(response.status_code, 200)
        return cast(dict[str, str], self.body(response)["data"]["tokens"])

    def use(self, tokens: dict[str, str]) -> None:
        self.api.credentials(HTTP_AUTHORIZATION="Bearer " + tokens["access"])


class AuthTests(ApiTestMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = User.objects.create(
            username="hero",
            email="hero@questly.app",
            phone_number="+6280000000001",
            password=make_password(PASSWORD),
        )

    def test_login_returns_token_pair(self) -> None:
        tokens = self.login()

        self.assertEqual(set(tokens), {"access", "refresh"})

    def test_login_rejects_wrong_password(self) -> None:
        response = self.post(
            "/api/auth/login/",
            {"email": self.user.email, "password": "wrong-password"},
        )

        self.assertEqual(response.status_code, 401)

    def test_login_rejects_banned_account(self) -> None:
        self.user.account_status = AccountStatus.BANNED
        self.user.save()

        response = self.post(
            "/api/auth/login/",
            {"email": self.user.email, "password": PASSWORD},
        )

        self.assertEqual(response.status_code, 403)

    def test_protected_endpoint_requires_token(self) -> None:
        self.assertEqual(self.get("/api/users/me/").status_code, 401)

    def test_protected_endpoint_accepts_access_token(self) -> None:
        self.use(self.login())

        self.assertEqual(self.get("/api/users/me/").status_code, 200)

    def test_refresh_returns_usable_access_token(self) -> None:
        tokens = self.login()

        response = self.post("/api/auth/refresh/", {"refresh": tokens["refresh"]})

        self.assertEqual(response.status_code, 200)
        self.use({"access": self.body(response)["data"]["access"]})
        self.assertEqual(self.get("/api/users/me/").status_code, 200)

    def test_refresh_rejects_access_token(self) -> None:
        tokens = self.login()

        response = self.post("/api/auth/refresh/", {"refresh": tokens["access"]})

        self.assertEqual(response.status_code, 401)

    def test_logout_revokes_access_and_refresh(self) -> None:
        tokens = self.login()
        self.use(tokens)

        logout = self.post("/api/auth/logout/", {"refresh": tokens["refresh"]})

        self.assertEqual(logout.status_code, 200)
        self.assertEqual(self.get("/api/users/me/").status_code, 401)
        refreshed = self.post("/api/auth/refresh/", {"refresh": tokens["refresh"]})
        self.assertEqual(refreshed.status_code, 401)

    def test_logout_rejects_foreign_refresh_token(self) -> None:
        User.objects.create(
            username="rival",
            email="rival@questly.app",
            phone_number="+6280000000002",
            password=make_password(PASSWORD),
        )
        foreign = self.login("rival@questly.app")
        tokens = self.login()
        self.use(tokens)

        response = self.post("/api/auth/logout/", {"refresh": foreign["refresh"]})

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.get("/api/users/me/").status_code, 200)

    def test_logout_requires_refresh_token(self) -> None:
        tokens = self.login()
        self.use(tokens)

        response = self.post("/api/auth/logout/", {})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.get("/api/users/me/").status_code, 200)

    def test_public_endpoints_ignore_revoked_access_token(self) -> None:
        tokens = self.login()
        self.use(tokens)
        self.post("/api/auth/logout/", {"refresh": tokens["refresh"]})

        login = self.post(
            "/api/auth/login/",
            {"email": self.user.email, "password": PASSWORD},
        )
        register = self.post(
            "/api/auth/register/",
            {
                "username": "newcomer",
                "email": "newcomer@questly.app",
                "phone_number": "+6280000000003",
                "password": PASSWORD,
            },
        )

        self.assertEqual(login.status_code, 200)
        self.assertEqual(register.status_code, 201)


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
