from django.contrib.auth.hashers import make_password
from rest_framework.test import APIClient

from apps.users.enums import AccountStatus
from apps.users.models import User
from config.errors import ErrorCode

from .helpers import PASSWORD, ApiTestMixin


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
            "/api/v1/auth/login/",
            {"email": self.user.email, "password": "wrong-password"},
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.INVALID_CREDENTIALS
        )

    def test_login_rejects_banned_account(self) -> None:
        self.user.account_status = AccountStatus.BANNED
        self.user.save()

        response = self.post(
            "/api/v1/auth/login/",
            {"email": self.user.email, "password": PASSWORD},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.ACCOUNT_BANNED)

    def test_protected_endpoint_requires_token(self) -> None:
        self.assertEqual(self.get("/api/v1/users/me/").status_code, 401)

    def test_an_authentication_failure_uses_the_project_envelope(self) -> None:
        # DRF answers {"detail": ...} before any view runs. A client should not
        # have to understand two shapes, so the handler folds it into the same
        # envelope every view uses.
        response = self.get("/api/v1/users/me/")

        body = self.body(response)
        self.assertIn("error", body)
        self.assertIn("message", body["error"])
        self.assertNotIn("detail", body)

    def test_an_invalid_token_keeps_its_machine_readable_code(self) -> None:
        self.api.credentials(HTTP_AUTHORIZATION="Bearer not-a-real-token")

        body = self.body(self.get("/api/v1/users/me/"))

        self.assertIn("error", body)
        self.assertEqual(body["error"]["code"], ErrorCode.AUTHENTICATION_REQUIRED)

    def test_protected_endpoint_accepts_access_token(self) -> None:
        self.use(self.login())

        self.assertEqual(self.get("/api/v1/users/me/").status_code, 200)

    def test_refresh_returns_usable_access_token(self) -> None:
        tokens = self.login()

        response = self.post("/api/v1/auth/refresh/", {"refresh": tokens["refresh"]})

        self.assertEqual(response.status_code, 200)
        self.use({"access": self.body(response)["data"]["access"]})
        self.assertEqual(self.get("/api/v1/users/me/").status_code, 200)

    def test_refresh_rejects_access_token(self) -> None:
        tokens = self.login()

        response = self.post("/api/v1/auth/refresh/", {"refresh": tokens["access"]})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.REFRESH_TOKEN_INVALID
        )

    def test_logout_revokes_access_and_refresh(self) -> None:
        tokens = self.login()
        self.use(tokens)

        logout = self.post("/api/v1/auth/logout/", {"refresh": tokens["refresh"]})

        self.assertEqual(logout.status_code, 200)
        self.assertEqual(self.get("/api/v1/users/me/").status_code, 401)
        refreshed = self.post("/api/v1/auth/refresh/", {"refresh": tokens["refresh"]})
        self.assertEqual(refreshed.status_code, 401)
        self.assertEqual(
            self.body(refreshed)["error"]["code"], ErrorCode.REFRESH_TOKEN_REVOKED
        )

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

        response = self.post("/api/v1/auth/logout/", {"refresh": foreign["refresh"]})

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.REFRESH_TOKEN_WRONG_USER
        )
        self.assertEqual(self.get("/api/v1/users/me/").status_code, 200)

    def test_logout_requires_refresh_token(self) -> None:
        tokens = self.login()
        self.use(tokens)

        response = self.post("/api/v1/auth/logout/", {})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.REFRESH_TOKEN_REQUIRED
        )
        self.assertEqual(self.get("/api/v1/users/me/").status_code, 200)

    def test_public_endpoints_ignore_revoked_access_token(self) -> None:
        tokens = self.login()
        self.use(tokens)
        self.post("/api/v1/auth/logout/", {"refresh": tokens["refresh"]})

        login = self.post(
            "/api/v1/auth/login/",
            {"email": self.user.email, "password": PASSWORD},
        )
        register = self.post(
            "/api/v1/auth/register/",
            {
                "username": "newcomer",
                "email": "newcomer@questly.app",
                "phone_number": "+6280000000003",
                "password": PASSWORD,
            },
        )

        self.assertEqual(login.status_code, 200)
        self.assertEqual(register.status_code, 201)
