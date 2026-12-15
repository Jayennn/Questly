"""Re-registering over an abandoned signup must not lock the person out.

The rules under test are the two halves of `register_user`'s recovery path:

- **Case A** — the same unverified address is re-registered: the row is
  revived with the submitted credentials and a fresh OTP is sent. Notably the
  revived row keeps no memory of its old username, phone or password: what the
  caller sends now is what the account holds.
- **Case B** — a *new* address reuses a username or phone a stale row holds:
  the stale row is deleted and the registration proceeds.

And the boundary both must respect: a verified account's email, username or
phone is never surrendered, by recovery or by deletion. A serializer refusal
leaves every row standing — the verified one because it is the point of the
rule, the unverified one because deletion happens only after validation
passes.
"""

import re
from datetime import timedelta
from io import StringIO
from typing import Any

from django.contrib.auth.hashers import check_password
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.http import HttpResponse
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.users.models import User
from apps.users.services.email_otp import _cooldown_key
from config.errors import ErrorCode

from .helpers import PASSWORD, ApiTestMixin


def latest_code() -> str:
    match = re.search(r"\b(\d{6})\b", str(mail.outbox[-1].body))
    assert match is not None, "verification email has no six-digit code"
    return match.group(1)


class ReregisterUnverifiedEmailTests(ApiTestMixin):
    """Case A: the same address, a second attempt at finishing the signup."""

    def setUp(self) -> None:
        self.api = APIClient()
        mail.outbox.clear()
        self.payload = {
            "username": "otpuser",
            "email": "recover@questly.app",
            "phone_number": "+6280000000201",
            "password": PASSWORD,
        }
        first = self.post("/api/v1/auth/register/", self.payload)
        assert first.status_code == 201, self.body(first)
        self.stale = User.objects.get(email="recover@questly.app")

    def reregister(self, **overrides: str) -> dict[str, Any]:
        payload: dict[str, str] = {**self.payload, **overrides}
        response = self.post("/api/v1/auth/register/", payload)
        return {"response": response, "body": self.body(response)}

    def test_same_credentials_reregister_succeeds_and_resends(self) -> None:
        cache.delete(_cooldown_key(self.stale.email))
        result = self.reregister()

        self.assertEqual(result["response"].status_code, 201)
        self.assertEqual(
            result["body"]["data"],
            {"email": self.stale.email, "verification_required": True},
        )
        self.assertEqual(User.objects.filter(email=self.stale.email).count(), 1)
        self.assertEqual(len(mail.outbox), 2)
        # The code in the newest email verifies the row it was sent to.
        self.assertEqual(
            self.post(
                "/api/v1/auth/verify-otp/",
                {"email": self.stale.email, "code": latest_code()},
            ).status_code,
            200,
        )

    def test_reregister_replaces_username_phone_and_password(self) -> None:
        cache.delete(_cooldown_key(self.stale.email))
        result = self.reregister(
            username="renamed",
            phone_number="+6280000000202",
            password="NewPassword456!",
        )

        self.assertEqual(result["response"].status_code, 201)
        revived = User.objects.get(email=self.stale.email)
        self.assertEqual(revived.id, self.stale.id)
        self.assertEqual(revived.username, "renamed")
        self.assertEqual(revived.phone_number, "+6280000000202")
        # The old password is gone, the new one authenticates.
        self.assertFalse(check_password(PASSWORD, revived.password))
        self.assertTrue(check_password("NewPassword456!", revived.password))

    def test_reregister_within_cooldown_succeeds_without_a_second_email(self) -> None:
        result = self.reregister()

        self.assertEqual(result["response"].status_code, 201)
        # One email total: registration's, not a second one — the code already
        # in that inbox is still valid inside the resend window.
        self.assertEqual(len(mail.outbox), 1)


class ReregisterOverStaleIdentifiersTests(ApiTestMixin):
    """Case B: a new address, a username or phone a stale row holds."""

    def setUp(self) -> None:
        self.api = APIClient()
        mail.outbox.clear()
        self.stale = User.objects.create(
            username="ghost",
            email="ghost@questly.app",
            phone_number="+6280000000203",
            password=PASSWORD,
            is_email_verified=False,
        )
        self.payload = {
            "username": "newcomer",
            "email": "newcomer@questly.app",
            "phone_number": "+6280000000204",
            "password": PASSWORD,
        }

    def test_stale_username_is_cleared_and_registration_succeeds(self) -> None:
        response = self.post(
            "/api/v1/auth/register/", {**self.payload, "username": "ghost"}
        )

        self.assertEqual(response.status_code, 201)
        self.assertFalse(User.objects.filter(email="ghost@questly.app").exists())
        newcomer = User.objects.get(email="newcomer@questly.app")
        self.assertEqual(newcomer.username, "ghost")

    def test_stale_phone_number_is_cleared_and_registration_succeeds(self) -> None:
        response = self.post(
            "/api/v1/auth/register/",
            {**self.payload, "phone_number": self.stale.phone_number},
        )

        self.assertEqual(response.status_code, 201)
        self.assertFalse(User.objects.filter(email="ghost@questly.app").exists())

    def test_a_verified_account_is_never_deleted_as_stale(self) -> None:
        # The verified account holds an unrelated name; the unverified ghost
        # holds the phone. Only the ghost may be cleared.
        self.verified = User.objects.create(
            username="verified-hero",
            email="verified-ghost@questly.app",
            phone_number="+6280000000205",
            password=PASSWORD,
            is_email_verified=True,
        )
        response = self.post(
            "/api/v1/auth/register/",
            {
                **self.payload,
                "username": "newcomer",
                "phone_number": self.stale.phone_number,
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(User.objects.filter(email=self.verified.email).exists())
        self.assertFalse(User.objects.filter(email=self.stale.email).exists())


class VerifiedCollisionTests(ApiTestMixin):
    """A verified account's identifiers are refused, and nothing is deleted."""

    def setUp(self) -> None:
        self.api = APIClient()
        mail.outbox.clear()
        self.verified = User.objects.create(
            username="hero",
            email="hero@questly.app",
            phone_number="+6280000000206",
            password=PASSWORD,
            is_email_verified=True,
        )
        self.stale = User.objects.create(
            username="ghost",
            email="ghost@questly.app",
            phone_number="+6280000000207",
            password=PASSWORD,
            is_email_verified=False,
        )

    def register(self, **overrides: str) -> HttpResponse:
        payload: dict[str, str] = {
            "username": "newcomer",
            "email": "newcomer@questly.app",
            "phone_number": "+6280000000208",
            "password": PASSWORD,
            **overrides,
        }
        return self.post("/api/v1/auth/register/", payload)

    def assert_refused(self, response: HttpResponse) -> None:
        self.assertEqual(response.status_code, 400)
        body = self.body(response)
        self.assertEqual(body["error"]["code"], ErrorCode.VALIDATION_ERROR)
        # The recovery sweep never ran: the stale row survives alongside the
        # verified account it collided against.
        self.assertTrue(User.objects.filter(email=self.stale.email).exists())
        self.assertTrue(User.objects.filter(email=self.verified.email).exists())

    def test_verified_email_is_refused(self) -> None:
        self.assert_refused(self.register(email="HERO@questly.app"))

    def test_verified_username_is_refused(self) -> None:
        self.assert_refused(self.register(username="HERO"))

    def test_verified_phone_number_is_refused(self) -> None:
        self.assert_refused(self.register(phone_number=self.verified.phone_number))


class PurgeUnverifiedUsersTests(TestCase):
    """The 24-hour sweep reclaims what recovery on demand cannot."""

    def setUp(self) -> None:
        self.out = StringIO()
        self.old = User.objects.create(
            username="abandoned",
            email="abandoned@questly.app",
            phone_number="+6280000000209",
            password=PASSWORD,
            is_email_verified=False,
        )
        # `created_at` is `auto_now_add`, so the age has to be backdated with an
        # UPDATE after the insert; passing it to `create()` is silently ignored.
        User.objects.filter(pk=self.old.pk).update(
            created_at=timezone.now() - timedelta(hours=25)
        )
        self.recent = User.objects.create(
            username="fresh",
            email="fresh@questly.app",
            phone_number="+6280000000210",
            password=PASSWORD,
            is_email_verified=False,
        )
        self.verified = User.objects.create(
            username="seasoned",
            email="seasoned@questly.app",
            phone_number="+6280000000211",
            password=PASSWORD,
            is_email_verified=True,
        )
        User.objects.filter(pk=self.verified.pk).update(
            created_at=timezone.now() - timedelta(days=3 * 365)
        )

    def purge(self, *args: str) -> str:
        call_command("purge_unverified_users", *args, stdout=self.out)
        return self.out.getvalue()

    def test_accounts_past_the_window_are_deleted(self) -> None:
        output = self.purge()

        self.assertFalse(User.objects.filter(email="abandoned@questly.app").exists())
        self.assertIn("Deleted 1 unverified account(s).", output)

    def test_recent_unverified_and_verified_accounts_survive(self) -> None:
        self.purge()

        self.assertTrue(User.objects.filter(email="fresh@questly.app").exists())
        self.assertTrue(User.objects.filter(email="seasoned@questly.app").exists())

    def test_dry_run_deletes_nothing(self) -> None:
        output = self.purge("--dry-run")

        self.assertTrue(User.objects.filter(email="abandoned@questly.app").exists())
        self.assertIn("Would delete", output)

    def test_account_with_financial_activity_survives(self) -> None:
        from apps.wallet.models import Wallet

        active = User.objects.create(
            username="has-wallet",
            email="has-wallet@questly.app",
            phone_number="+6280000000212",
            password=PASSWORD,
            is_email_verified=False,
        )
        User.objects.filter(pk=active.pk).update(
            created_at=timezone.now() - timedelta(hours=25)
        )
        Wallet.objects.create(user=active)

        self.purge()

        self.assertTrue(User.objects.filter(email="has-wallet@questly.app").exists())
