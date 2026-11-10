from django.contrib.auth.hashers import make_password
from rest_framework.test import APIClient

from apps.users.enums import AccountStatus
from apps.users.models import User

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
