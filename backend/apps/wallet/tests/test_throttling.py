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
        is_email_verified=True,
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
                self.api.post(
                    "/api/v1/wallet/top-ups/", {"amount": 50000}, format="json"
                ),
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
            response = cast(HttpResponse, self.api.get("/api/v1/wallet/"))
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
                "/api/v1/auth/login/",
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
                    "/api/v1/wallet/top-ups/webhook/",
                    {"event": "payment.succeeded", "data": {}},
                    format="json",
                ),
            )
            # 401: the token is wrong, so it is refused for that reason — the
            # point is that the throttle did not answer 429 first.
            self.assertEqual(response.status_code, 401)


class SettingsProbe(ThrottleIsolatedTestCase):
    """Reads a settings module in a subprocess.

    A subprocess rather than a reload: the value in this process was decided at
    import time, and reloading a settings module mid-suite is a way to break the
    tests that run after it. No test methods here — it exists to be inherited.
    """

    def read_settings(self, unset: str) -> dict[str, object]:
        env = {k: v for k, v in os.environ.items() if k != unset}
        values = self.run_settings_probe(
            "{'DEBUG': settings.DEBUG, 'HOSTS': settings.ALLOWED_HOSTS}", env=env
        )
        return cast(dict[str, object], values)

    def run_settings_probe(
        self,
        expression: str,
        *,
        module: str = "config.settings",
        env: dict[str, str] | None = None,
    ) -> object:
        """Import `module` in a subprocess and print `expression` as JSON.

        A subprocess, not a reload: the value in this process was decided at
        import time, and reloading a settings module mid-suite is a way to break
        the tests that run after it.
        """
        probe_env = dict(os.environ if env is None else env)
        # Named outright, not `setdefault`: the parent process exports
        # DJANGO_SETTINGS_MODULE, so a child would inherit the suite's module
        # and the probe would read the wrong settings.
        probe_env["DJANGO_SETTINGS_MODULE"] = module
        # The suite's own key, so the subprocess gets past the SECRET_KEY check.
        probe_env["DJANGO_SECRET_KEY"] = "subprocess-not-a-real-secret"
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import django, json;"
                "django.setup();"
                "from django.conf import settings;"
                f"print(json.dumps({expression}))",
            ],
            capture_output=True,
            text=True,
            env=probe_env,
            cwd=str(self.settings_module_dir()),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    @staticmethod
    def settings_module_dir() -> "os.PathLike[str]":
        from django.conf import settings

        return Path(settings.BASE_DIR)


class SettingsTests(SettingsProbe):
    """The two settings whose unsafe value used to be the default."""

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


class TestSettingsTests(SettingsProbe):
    """The suite must not read a rate limit from the developer's `.env`.

    `config.settings_test` pins every scope to a literal, and `manage.py test`
    selects it. Both halves are checked here, because either alone is enough to
    reintroduce the defect: a pinned module nothing loads changes nothing, and a
    module that still consults the environment is not pinned.

    The subprocess gets a hostile environment — ceilings high enough that a test
    walking to the limit would never see a `429` — which is exactly the state a
    developer's `.env` can put the suite in.
    """

    def test_the_suite_runs_against_the_pinned_rates(self) -> None:
        from django.conf import settings

        from config.settings_test import TEST_THROTTLE_RATES

        rates = cast(dict[str, str], settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"])

        self.assertEqual(rates, TEST_THROTTLE_RATES)

    def test_a_local_override_does_not_reach_the_suite(self) -> None:
        from config.settings_test import TEST_THROTTLE_RATES

        env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("DJANGO_THROTTLE_")
        }
        # One raised, one malformed: the first would let a test walk past the
        # limit, the second makes `config.settings` refuse to import at all.
        env["DJANGO_THROTTLE_LOGIN"] = "999/min"
        env["DJANGO_THROTTLE_TOP_UP"] = "not-a-rate"

        rates = cast(
            dict[str, str],
            self.run_settings_probe(
                "settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']",
                module="config.settings_test",
                env=env,
            ),
        )

        self.assertEqual(rates, TEST_THROTTLE_RATES)

    def test_a_scope_with_no_pinned_rate_is_a_startup_error(self) -> None:
        """A scope added to `config.settings` alone would read `.env` again.

        Checked in a subprocess because it raises at import, which would take
        this process down with it.
        """
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import django, os;"
                "os.environ.setdefault("
                "'DJANGO_SETTINGS_MODULE', 'config.settings_test');"
                "django.setup();"
                # A scope added to the product settings and forgotten here.
                "import config.settings;"
                "config.settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']["
                "'new-scope'] = '5/hour';"
                "import importlib, config.settings_test;"
                "importlib.reload(config.settings_test)",
            ],
            capture_output=True,
            text=True,
            env={**os.environ, "DJANGO_SECRET_KEY": "subprocess-not-a-real-secret"},
            cwd=str(self.settings_module_dir()),
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("throttle scopes", result.stderr)
        self.assertIn("new-scope", result.stderr)
