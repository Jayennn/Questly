"""Email OTP verification: register → verify-otp / resend-otp / unverified login."""

import re
from smtplib import SMTPException
from unittest import mock

from django.contrib.auth.hashers import make_password
from django.core import mail
from django.core.cache import cache
from django.http import HttpResponse
from rest_framework.test import APIClient

from apps.users.models import User
from apps.users.services.email_otp import (
    _cooldown_key,
    _otp_key,
    issue_otp,
)
from config.errors import ErrorCode

from .helpers import PASSWORD, ApiTestMixin


def latest_code() -> str:
    match = re.search(r"\b(\d{6})\b", str(mail.outbox[-1].body))
    assert match is not None, "verification email has no six-digit code"
    return match.group(1)


class EmailOtpTests(ApiTestMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        mail.outbox.clear()
        self.email = "otp-user@questly.app"
        self.register_response = self.post(
            "/api/v1/auth/register/",
            {
                "username": "otpuser",
                "email": self.email,
                "phone_number": "+6280000000101",
                "password": PASSWORD,
            },
        )

    def verify(self, code: str) -> HttpResponse:
        return self.post(
            "/api/v1/auth/verify-otp/", {"email": self.email, "code": code}
        )

    def test_register_returns_verification_required_and_no_tokens(self) -> None:
        self.assertEqual(self.register_response.status_code, 201)
        data = self.body(self.register_response)["data"]
        self.assertEqual(data, {"email": self.email, "verification_required": True})

        user = User.objects.get(email=self.email)
        self.assertFalse(user.is_email_verified)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(self.email, mail.outbox[0].to)
        self.assertTrue(re.search(r"\b\d{6}\b", str(mail.outbox[0].body)))

    def test_valid_code_marks_verified_and_issues_tokens(self) -> None:
        response = self.verify(latest_code())

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(set(data["tokens"]), {"access", "refresh"})
        self.assertEqual(data["user"]["email"], self.email)
        self.assertTrue(User.objects.get(email=self.email).is_email_verified)

        # The code is single-use.
        again = self.verify(latest_code())
        self.assertEqual(again.status_code, 400)
        self.assertEqual(self.body(again)["error"]["code"], ErrorCode.OTP_EXPIRED)

    def test_wrong_code_returns_otp_invalid(self) -> None:
        code = latest_code()
        wrong = "000000" if code != "000000" else "111111"
        response = self.verify(wrong)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.OTP_INVALID)
        self.assertFalse(User.objects.get(email=self.email).is_email_verified)

    def test_malformed_code_is_otp_invalid_not_validation_error(self) -> None:
        response = self.verify("12ab")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.OTP_INVALID)

    def test_five_wrong_guesses_burn_the_code(self) -> None:
        code = latest_code()
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(5):
            response = self.verify(wrong)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(
                self.body(response)["error"]["code"], ErrorCode.OTP_INVALID
            )

        # The code is gone: even the right one is now expired.
        response = self.verify(code)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.OTP_EXPIRED)

    def test_unknown_email_verify_is_otp_invalid(self) -> None:
        response = self.post(
            "/api/v1/auth/verify-otp/",
            {"email": "nobody@questly.app", "code": "123456"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.OTP_INVALID)

    def test_expired_code_returns_otp_expired(self) -> None:
        cache.delete(_otp_key(self.email))
        response = self.verify("123456")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.OTP_EXPIRED)

    def test_resend_enforces_cooldown(self) -> None:
        response = self.post("/api/v1/auth/resend-otp/", {"email": self.email})

        self.assertEqual(response.status_code, 429)
        self.assertEqual(self.body(response)["error"]["code"], ErrorCode.OTP_COOLDOWN)
        self.assertEqual(len(mail.outbox), 1)

    def test_resend_after_cooldown_sends_a_new_code(self) -> None:
        cache.delete(_cooldown_key(self.email))
        response = self.post("/api/v1/auth/resend-otp/", {"email": self.email})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(self.verify(latest_code()).status_code, 200)

    def test_resend_is_generic_for_unknown_and_verified(self) -> None:
        unknown = self.post("/api/v1/auth/resend-otp/", {"email": "nobody@questly.app"})
        self.assertEqual(unknown.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)

        cache.delete(_cooldown_key(self.email))
        self.assertEqual(self.verify(latest_code()).status_code, 200)
        verified = self.post("/api/v1/auth/resend-otp/", {"email": self.email})
        self.assertEqual(verified.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)

    def test_unverified_login_returns_email_not_verified_and_sends_code(self) -> None:
        # Registration already sent one code and started the cooldown, so the
        # first login does not resend.
        first = self.post(
            "/api/v1/auth/login/", {"email": self.email, "password": PASSWORD}
        )
        self.assertEqual(first.status_code, 403)
        self.assertEqual(
            self.body(first)["error"]["code"], ErrorCode.EMAIL_NOT_VERIFIED
        )
        self.assertEqual(len(mail.outbox), 1)

        # Once the cooldown passes, the same login sends a fresh code.
        cache.delete(_cooldown_key(self.email))
        second = self.post(
            "/api/v1/auth/login/", {"email": self.email, "password": PASSWORD}
        )
        self.assertEqual(second.status_code, 403)
        self.assertEqual(len(mail.outbox), 2)

    def test_unverified_login_still_rejects_a_wrong_password_first(self) -> None:
        response = self.post(
            "/api/v1/auth/login/",
            {"email": self.email, "password": "wrong-password"},
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.INVALID_CREDENTIALS
        )

    def test_verified_account_logs_in_normally(self) -> None:
        self.assertEqual(self.verify(latest_code()).status_code, 200)
        login = self.post(
            "/api/v1/auth/login/", {"email": self.email, "password": PASSWORD}
        )

        self.assertEqual(login.status_code, 200)
        self.assertIn("tokens", self.body(login)["data"])

    def test_delivery_failure_is_logged_with_recipient_and_error(self) -> None:
        with (
            mock.patch(
                "apps.users.services.email_otp.EmailMultiAlternatives.send",
                side_effect=SMTPException("535 Authentication Credentials Invalid"),
            ),
            self.assertLogs("apps.users.services.email_otp", level="ERROR") as logs,
        ):
            issue_otp("delivery-failure@questly.app")

        output = "\n".join(logs.output)
        self.assertIn("Failed to send OTP verification email", output)
        self.assertIn("delivery-failure@questly.app", output)
        self.assertIn("535 Authentication Credentials Invalid", output)


class ExistingAccountCompatibilityTests(ApiTestMixin):
    def setUp(self) -> None:
        self.api = APIClient()

    def test_directly_created_verified_account_can_log_in(self) -> None:
        user = User.objects.create(
            username="legacy",
            email="legacy@questly.app",
            phone_number="+6280000000102",
            password=make_password(PASSWORD),
            is_email_verified=True,
        )

        tokens = self.login(user.email)
        self.assertEqual(set(tokens), {"access", "refresh"})
