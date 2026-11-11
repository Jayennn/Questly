"""Rate limits: the endpoints that cost money or reach a third party have a ceiling.

The test that matters is not "the setting exists" — it is that the eleventh call
is refused. A throttle configured with a scope no view carries is a line of
settings that does nothing, and this suite would have gone green anyway.
"""

import json
import os
import subprocess
import sys
from itertools import count
from pathlib import Path
from typing import cast
from unittest.mock import patch

from django.contrib.auth.hashers import make_password
from django.http import HttpResponse
from django.test import override_settings
from rest_framework.test import APIClient

from apps.users.models import User
from apps.wallet.models import TopUp
from apps.wallet.services import xendit
from config.testing import ThrottleIsolatedTestCase

PASSWORD = "Password123!"
_SEQUENCE = count(1)

PAYMENT_REQUEST = {
    "payment_request_id": "pr-throttle",
    "reference_id": "topup_throttle",
    "status": "REQUIRES_ACTION",
    "channel_code": "QRIS",
    "request_amount": 50000,
    "actions": [{"descriptor": "QR_STRING", "value": "some-random-qr-string"}],
}


def make_user() -> User:
    index = next(_SEQUENCE)
    return User.objects.create(
        username=f"limited{index}",
        email=f"limited{index}@questly.app",
        phone_number=f"+62812347{index:05d}",
        password=make_password(PASSWORD),
    )


class TopUpThrottleTests(ThrottleIsolatedTestCase):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user()
        self.api.force_authenticate(self.user)

    def create(self) -> int:
        # A fresh id per call: the gateway's id is unique, and a stub that
        # repeats it would fail on that constraint rather than on the throttle.
        unique = dict(PAYMENT_REQUEST, payment_request_id=f"pr-{next(_SEQUENCE)}")
        with patch.object(xendit, "create_qris_payment", return_value=unique):
            response = cast(
                HttpResponse,
                self.api.post("/api/wallet/top-ups/", {"amount": 50000}, format="json"),
            )
            return response.status_code

    def test_the_limit_refuses_after_the_allowance(self) -> None:
        """Each call creates a real invoice, so the allowance is bounded."""
        for _ in range(30):
            self.assertEqual(self.create(), 201)

        self.assertEqual(self.create(), 429)

    def test_a_refused_call_creates_no_row(self) -> None:
        for _ in range(30):
            self.create()
        before = TopUp.objects.filter(user=self.user).count()

        self.create()

        self.assertEqual(TopUp.objects.filter(user=self.user).count(), before)

    def test_the_limit_is_per_account(self) -> None:
        """One account exhausting its allowance must not lock out another."""
        for _ in range(30):
            self.create()

        other = make_user()
        self.api.force_authenticate(other)

        self.assertEqual(self.create(), 201)

    def test_the_allowance_is_not_spent_by_reading_the_balance(self) -> None:
        """Cheap reads are not limited; only creating a top-up is."""
        for _ in range(20):
            response = cast(HttpResponse, self.api.get("/api/wallet/"))
            self.assertEqual(response.status_code, 200)

        self.assertEqual(self.create(), 201)


class LoginThrottleTests(ThrottleIsolatedTestCase):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user()

    def attempt(self, password: str = "wrong-password") -> int:
        response = cast(
            HttpResponse,
            self.api.post(
                "/api/auth/login/",
                {"email": self.user.email, "password": password},
                format="json",
            ),
        )
        return response.status_code

    def test_guessing_is_cut_off(self) -> None:
        for _ in range(20):
            self.assertEqual(self.attempt(), 401)

        self.assertEqual(self.attempt(), 429)

    def test_a_correct_password_is_still_refused_once_the_limit_is_hit(self) -> None:
        """The limiter runs before the password is checked — that is the point.

        If a correct guess were let through, the limit would only slow an
        attacker down rather than stop them.
        """
        for _ in range(20):
            self.attempt()

        self.assertEqual(self.attempt(PASSWORD), 429)


@override_settings(XENDIT_WEBHOOK_TOKEN="throttle-test-token")
class WebhookThrottleTests(ThrottleIsolatedTestCase):
    """The token is supplied here, not read from the environment.

    Without it the endpoint fails closed with 503 on every call — correct
    behaviour, but it would make this test assert the wrong refusal. What it is
    checking is that the *throttle* did not answer first.
    """

    def test_a_burst_of_callbacks_is_accepted(self) -> None:
        """Xendit retries; the ceiling is far above a legitimate burst."""
        api = APIClient()

        for _ in range(20):
            response = cast(
                HttpResponse,
                api.post(
                    "/api/wallet/top-ups/webhook/",
                    {"event": "payment.succeeded", "data": {}},
                    format="json",
                ),
            )
            # 401: the token is wrong, so it is refused for that reason — the
            # point is that the throttle did not answer 429 first.
            self.assertEqual(response.status_code, 401)


class SettingsTests(ThrottleIsolatedTestCase):
    """The two settings whose unsafe value used to be the default.

    Read in a subprocess with the variable removed, because the value in this
    process was decided at import time and reloading a settings module mid-suite
    is a way to break the tests that run after it.
    """

    def read_settings(self, unset: str) -> dict[str, object]:
        env = {k: v for k, v in os.environ.items() if k != unset}
        # The suite's own key, so the subprocess gets past the SECRET_KEY check.
        env["DJANGO_SECRET_KEY"] = "subprocess-not-a-real-secret"
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import django, os, json;"
                "os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings');"
                "django.setup();"
                "from django.conf import settings;"
                "print(json.dumps({'DEBUG': settings.DEBUG,"
                " 'HOSTS': settings.ALLOWED_HOSTS}))",
            ],
            capture_output=True,
            text=True,
            env=env,
            cwd=str(self.settings_module_dir()),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return cast(dict[str, object], json.loads(result.stdout))

    @staticmethod
    def settings_module_dir() -> "os.PathLike[str]":
        from django.conf import settings

        return Path(settings.BASE_DIR)

    def test_debug_is_off_when_the_variable_is_absent(self) -> None:
        """A debug page prints SECRET_KEY on any 500, so off is the default."""
        values = self.read_settings("DJANGO_DEBUG")

        self.assertIs(values["DEBUG"], False)

    def test_a_wildcard_host_is_not_the_default(self) -> None:
        """`["*"]` accepts every Host header, which defeats the host check."""
        values = self.read_settings("DJANGO_ALLOWED_HOSTS")
        hosts = cast(list[str], values["HOSTS"])

        self.assertNotIn("*", hosts)

    def test_local_hosts_still_work_by_default(self) -> None:
        """The safe default must not break development."""
        values = self.read_settings("DJANGO_ALLOWED_HOSTS")
        hosts = cast(list[str], values["HOSTS"])

        self.assertIn("localhost", hosts)
        self.assertIn("127.0.0.1", hosts)
