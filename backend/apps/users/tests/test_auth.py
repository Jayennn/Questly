from django.contrib.auth.hashers import check_password, make_password
from django.core import mail
from django.http import HttpResponse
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
            is_email_verified=True,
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
            is_email_verified=True,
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


class RegisterTests(ApiTestMixin):
    """E-01, on the identifiers that are not plain unique columns."""

    def setUp(self) -> None:
        self.api = APIClient()
        self.user = User.objects.create(
            username="hero",
            email="hero@questly.app",
            phone_number="+6280000000001",
            password=make_password(PASSWORD),
            is_email_verified=True,
        )

    def register(self, **overrides: str) -> HttpResponse:
        payload = {
            "username": "newcomer",
            "email": "newcomer@questly.app",
            "phone_number": "+6280000000002",
            "password": PASSWORD,
        }
        payload.update(overrides)
        return self.post("/api/v1/auth/register/", payload)

    def test_a_taken_username_is_a_field_error_not_a_server_error(self) -> None:
        response = self.register(username="HERO")

        self.assertEqual(response.status_code, 400)
        body = self.body(response)
        self.assertEqual(body["error"]["code"], ErrorCode.VALIDATION_ERROR)
        self.assertIn("username", body["error"]["details"])
        self.assertFalse(User.objects.filter(email="newcomer@questly.app").exists())

    def test_a_one_character_username_is_refused(self) -> None:
        response = self.register(username="x")

        self.assertEqual(response.status_code, 400)
        self.assertIn("username", self.body(response)["error"]["details"])

    def test_a_whitespace_only_username_is_refused(self) -> None:
        response = self.register(username="   ")

        self.assertEqual(response.status_code, 400)
        self.assertIn("username", self.body(response)["error"]["details"])

    def test_a_duplicate_email_is_refused_regardless_of_case(self) -> None:
        """E-01 stores the address lowercased and calls it unique.

        The column is case-sensitive, so without the check `New@x.com` and
        `new@x.com` would be two accounts — and the login, which matches
        `iexact`, would sign into whichever row it happened to find.
        """
        response = self.register(email="HERO@questly.app")

        self.assertEqual(response.status_code, 400)
        self.assertIn("email", self.body(response)["error"]["details"])
        self.assertEqual(User.objects.count(), 1)

    def test_the_email_is_stored_lowercased(self) -> None:
        response = self.register(email="New.Comer@Questly.App")

        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email="new.comer@questly.app")
        self.assertEqual(user.email, "new.comer@questly.app")

    def test_an_email_longer_than_the_column_is_refused(self) -> None:
        """The ceiling has to be stated on the field, not inherited from the model.

        Declaring `email` explicitly is what enables the case-insensitive
        duplicate check; it also drops the `max_length` DRF would have generated
        from the column, so without restating it a long address reaches the
        database and fails there as a 500.
        """
        response = self.register(email="a" * 250 + "@example.com")

        self.assertEqual(response.status_code, 400)
        self.assertIn("email", self.body(response)["error"]["details"])

    def test_a_local_format_phone_number_is_refused(self) -> None:
        """`0812…` is what people type; `+62812…` is what the platform stores.

        Nothing else formats a number for display, so a local-format row would be
        a contact detail no client can dial.
        """
        response = self.register(phone_number="0812000000002")

        self.assertEqual(response.status_code, 400)
        self.assertIn("phone_number", self.body(response)["error"]["details"])

    def test_a_non_numeric_phone_number_is_refused(self) -> None:
        response = self.register(phone_number="not-a-phone")

        self.assertEqual(response.status_code, 400)
        self.assertIn("phone_number", self.body(response)["error"]["details"])

    def test_a_password_without_a_digit_is_refused(self) -> None:
        response = self.register(password="abcdefgh")

        self.assertEqual(response.status_code, 400)
        self.assertIn("password", self.body(response)["error"]["details"])

    def test_a_password_without_a_letter_is_refused(self) -> None:
        response = self.register(password="12345678")

        self.assertEqual(response.status_code, 400)
        self.assertIn("password", self.body(response)["error"]["details"])

    def test_a_password_over_72_bytes_is_refused(self) -> None:
        """The ceiling is bytes, because that is what a password hash consumes.

        30 characters of a three-byte script is 90 bytes: accepted by a
        character count, truncated by anything with a 72-byte limit.
        """
        response = self.register(password="Aa1" + "\u4e16" * 29)

        self.assertEqual(response.status_code, 400)
        self.assertIn("password", self.body(response)["error"]["details"])

    def test_a_password_keeps_its_surrounding_spaces(self) -> None:
        """DRF trims whitespace by default, which would store a different secret.

        Both ends must agree: register stores exactly what was sent, and login
        accepts exactly that.
        """
        password = " pass1234 "
        response = self.register(password=password)

        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email="newcomer@questly.app")
        self.assertTrue(check_password(password, user.password))

        # The account is created unverified, so login needs the OTP confirmed
        # first; the code is in the message the registration sent.
        code = next(
            token
            for token in str(mail.outbox[0].body).split()
            if len(token.strip(".")) == 6 and token.strip(".").isdigit()
        ).strip(".")
        verified = self.post(
            "/api/v1/auth/verify-otp/",
            {"email": user.email, "code": code},
        )
        self.assertEqual(verified.status_code, 200)

        login = self.post(
            "/api/v1/auth/login/",
            {"email": user.email, "password": password},
        )
        self.assertEqual(login.status_code, 200)
