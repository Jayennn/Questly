"""Verification: only an admin decides, and the account's standing follows.

The tests that matter are the ones a plausible-looking implementation would
fail: a user approving themselves, a second pending submission, an approval that
leaves the account unverified, a rejection with no reason, and a demoted admin
keeping access.
"""

import json
from datetime import date, timedelta
from io import StringIO
from itertools import count
from typing import Any, cast

from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.core.management.base import CommandError
from django.http import HttpResponse
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.users.enums import (
    AccountStatus,
    Role,
    VerificationDecision,
    VerificationStatus,
)
from apps.users.models import User, VerificationSubmission
from apps.users.serializers.verification import VerificationSubmitSerializer
from config.errors import ErrorCode
from config.testing import ThrottleIsolatedTestCase
from config.testing_storage import TEST_BUCKET, TEST_REGION, private_bucket

PASSWORD = "Password123!"
_SEQUENCE = count(1)


def make_user(*, role: str = Role.USER, verified: bool = False) -> User:
    index = next(_SEQUENCE)
    return User.objects.create(
        username=f"verify{index}",
        email=f"verify{index}@questly.app",
        phone_number=f"+62812348{index:05d}",
        password=make_password(PASSWORD),
        is_email_verified=True,
        role=role,
        verification_status=(
            VerificationStatus.VERIFIED if verified else VerificationStatus.UNVERIFIED
        ),
    )


def submit_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "document_type": "ktp",
        "legal_name": "Budi Santoso",
        "id_number": "3201234567890123",
    }
    body.update(overrides)
    return body


def ktp_upload() -> Any:
    """A real encoded image, as the multipart part DRF hands the serializer."""
    from .test_documents import UploadFile, image_bytes

    return UploadFile(image_bytes(), name="ktp.jpg")


@override_settings(
    KTP_BUCKET_NAME=TEST_BUCKET,
    AWS_ACCESS_KEY_ID="testing",
    AWS_SECRET_ACCESS_KEY="testing",
    AWS_S3_ENDPOINT_URL=None,
    AWS_S3_REGION_NAME=TEST_REGION,
    AWS_S3_ADDRESSING_STYLE="virtual",
)
class VerificationApiMixin(ThrottleIsolatedTestCase):
    """A verification API test with a private bucket behind it.

    Storage is real (`moto`), not stubbed: an upload endpoint whose tests do not
    touch storage is an upload endpoint nobody has tested.
    """

    api: APIClient

    def setUp(self) -> None:
        # Entered for the whole test, so the bucket exists for every call.
        self.enterContext(private_bucket())
        self.api = APIClient()
        self.user = make_user()
        self.admin = make_user(role=Role.ADMIN)
        self.authenticate(self.user)

    def authenticate(self, user: User) -> None:
        self.api.force_authenticate(user)

    def post(self, path: str, data: dict[str, Any] | None = None) -> HttpResponse:
        return cast(HttpResponse, self.api.post(path, data or {}, format="json"))

    def post_multipart(self, path: str, data: dict[str, Any]) -> HttpResponse:
        return cast(HttpResponse, self.api.post(path, data, format="multipart"))

    def get(self, path: str) -> HttpResponse:
        return cast(HttpResponse, self.api.get(path))

    def body(self, response: HttpResponse) -> dict[str, Any]:
        return cast(dict[str, Any], json.loads(response.content))

    def submit(self, **overrides: Any) -> HttpResponse:
        body = submit_body(**overrides)
        body.setdefault("file", ktp_upload())
        return self.post_multipart("/api/v1/users/me/verification/", body)


class SubmissionTests(VerificationApiMixin):
    def test_submitting_puts_the_account_in_the_queue(self) -> None:
        response = self.submit()

        self.assertEqual(response.status_code, 201)
        self.user.refresh_from_db()
        self.assertEqual(
            self.user.verification_status, VerificationStatus.PENDING_REVIEW
        )
        self.assertEqual(
            VerificationSubmission.objects.filter(
                user=self.user, status=VerificationDecision.PENDING
            ).count(),
            1,
        )

    def test_the_submission_does_not_decide_itself(self) -> None:
        """A user may ask; only a reviewer may grant."""
        self.submit()

        self.user.refresh_from_db()
        self.assertNotEqual(self.user.verification_status, VerificationStatus.VERIFIED)

    def test_a_verified_account_cannot_submit_again(self) -> None:
        self.user.verification_status = VerificationStatus.VERIFIED
        self.user.save()

        response = self.submit()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.ACCOUNT_ALREADY_VERIFIED
        )
        self.assertEqual(VerificationSubmission.objects.count(), 0)

    def test_a_second_pending_submission_is_refused(self) -> None:
        self.submit()

        response = self.submit()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.VERIFICATION_ALREADY_PENDING,
        )
        self.assertEqual(
            VerificationSubmission.objects.filter(user=self.user).count(), 1
        )

    def test_a_rejected_account_may_resubmit(self) -> None:
        """A refusal is not a dead end; it is a correction to make."""
        self.submit()
        submission = VerificationSubmission.objects.get(user=self.user)
        self.authenticate(self.admin)
        self.post(
            f"/api/v1/admin/verifications/{submission.id}/reject/",
            {"reason": "Blurred document"},
        )

        self.authenticate(self.user)
        response = self.submit(legal_name="Budi Santoso Wijaya")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            VerificationSubmission.objects.filter(user=self.user).count(), 2
        )

    def test_the_identity_number_must_be_sixteen_digits(self) -> None:
        for bad in ("123", "abcdefghijklmnop", "32012345678901234"):
            with self.subTest(id_number=bad):
                response = self.submit(id_number=bad)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(
                    self.body(response)["error"]["code"],
                    ErrorCode.VERIFICATION_SUBMISSION_INVALID,
                )

        self.assertEqual(VerificationSubmission.objects.count(), 0)

    def test_a_too_short_legal_name_is_refused(self) -> None:
        response = self.submit(legal_name="Bu")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.VERIFICATION_SUBMISSION_INVALID,
        )

    def test_the_owner_sees_the_identity_number_masked(self) -> None:
        """A full national ID in a response ends up in logs and screenshots."""
        self.submit()

        response = self.get("/api/v1/users/me/verification/")

        data = self.body(response)["data"]
        self.assertEqual(data["id_number"], "************0123")
        self.assertNotIn("3201234567890123", json.dumps(self.body(response)))

    def test_reading_before_submitting_returns_null(self) -> None:
        response = self.get("/api/v1/users/me/verification/")

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(self.body(response)["data"])

    def test_submitting_requires_authentication(self) -> None:
        self.api.force_authenticate(None)

        self.assertEqual(self.submit().status_code, 401)

    def test_reading_the_status_does_not_spend_the_submission_allowance(
        self,
    ) -> None:
        """The ceiling is on submissions, not on looking.

        Both operations share one path, and the limit used to cover the whole
        view. Three reads — which is what a profile screen does on a few visits —
        then locked the account out of *reading* its own verification status for
        the rest of the day, so the screen could not even show why it refused.
        """
        # More reads than the 3/day ceiling, all of which must succeed.
        for attempt in range(6):
            with self.subTest(attempt=attempt):
                self.assertEqual(
                    self.get("/api/v1/users/me/verification/").status_code, 200
                )

    def test_submissions_still_hit_the_daily_ceiling(self) -> None:
        """The other half: the limit must still bound the expensive operation."""
        statuses = [self.submit().status_code for _ in range(4)]

        # The first three are processed (and refused as duplicates); the fourth
        # is refused by the throttle before reaching the view.
        self.assertEqual(statuses[:3], [201, 409, 409])
        self.assertEqual(statuses[3], 429)

    def test_reading_still_works_once_the_submission_ceiling_is_spent(self) -> None:
        for _ in range(4):
            self.submit()

        self.assertEqual(self.get("/api/v1/users/me/verification/").status_code, 200)


class BirthDateTests(VerificationApiMixin):
    """The date of birth printed on the e-KTP.

    It is stored because a reviewer compares the typed details against the card,
    and the withdrawal rule later needs a legal identity to match. It is refused
    when it cannot be a real date: a value nobody can check against a card is
    worse than an absent one, because the absence is visible and the wrong value
    is not.

    These go through the endpoint rather than the serializer, because the two
    things that can break independently are the multipart parsing and the
    service's passthrough — the serializer alone passing proves neither.
    """

    def test_a_birth_date_is_stored_and_returned(self) -> None:
        response = self.submit(birth_date="1990-02-28")

        self.assertEqual(response.status_code, 201)
        submission = VerificationSubmission.objects.get(user=self.user)
        self.assertEqual(submission.birth_date, date(1990, 2, 28))

        # And the owner reads back what they sent, as a plain ISO date.
        data = self.body(self.get("/api/v1/users/me/verification/"))["data"]
        self.assertEqual(data["birth_date"], "1990-02-28")

    def test_a_leap_day_is_accepted(self) -> None:
        response = self.submit(birth_date="1992-02-29")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            VerificationSubmission.objects.get(user=self.user).birth_date,
            date(1992, 2, 29),
        )

    def test_a_leap_day_that_does_not_exist_is_refused(self) -> None:
        """1991 was not a leap year, so there is no 29 February to print."""
        response = self.submit(birth_date="1991-02-29")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.VERIFICATION_SUBMISSION_INVALID,
        )
        self.assertEqual(VerificationSubmission.objects.count(), 0)

    def test_a_future_birth_date_is_refused(self) -> None:
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()

        response = self.submit(birth_date=tomorrow)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.VERIFICATION_SUBMISSION_INVALID,
        )
        self.assertEqual(VerificationSubmission.objects.count(), 0)

    def test_a_birth_date_before_nineteen_hundred_is_refused(self) -> None:
        """No e-KTP holder predates 1900; such a value is a typo, not a person."""
        response = self.submit(birth_date="1899-12-31")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.VERIFICATION_SUBMISSION_INVALID,
        )

        # The boundary itself is accepted, so the rule is "before 1900" and not
        # "1900 or earlier" — an off-by-one here would refuse a 126-year-old.
        self.assertEqual(self.submit(birth_date="1900-01-01").status_code, 201)

    def test_a_malformed_birth_date_is_refused(self) -> None:
        for bad in ("28-02-1990", "1990/02/28", "not-a-date"):
            with self.subTest(birth_date=bad):
                response = self.submit(birth_date=bad)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(
                    self.body(response)["error"]["code"],
                    ErrorCode.VERIFICATION_SUBMISSION_INVALID,
                )

        self.assertEqual(VerificationSubmission.objects.count(), 0)

    def test_the_birth_date_is_optional(self) -> None:
        """A client that does not collect it still submits successfully.

        This is what keeps the field backward compatible: the mobile form always
        sends one, but an older client that never heard of it must not start
        failing, and a submission made before the column existed has no answer to
        invent.
        """
        response = self.submit()

        self.assertEqual(response.status_code, 201)
        stored = VerificationSubmission.objects.get(user=self.user)
        self.assertIsNone(stored.birth_date)
        data = self.body(self.get("/api/v1/users/me/verification/"))["data"]
        self.assertIsNone(data["birth_date"])


class BirthDateSerializerTests(TestCase):
    """The one case multipart cannot express: an explicit `null`.

    Django's multipart encoder raises on a `None` value, and a JSON body cannot
    carry the document, so no request this endpoint accepts can send
    `birth_date: null`. The serializer still has to allow it, because
    `allow_null` is what makes "no answer" a legal state rather than a validation
    error — and a future client that posts JSON without a file would hit exactly
    that path.
    """

    def submit_data(self, **overrides: Any) -> dict[str, Any]:
        data: dict[str, Any] = {
            "document_type": "ktp",
            "legal_name": "Budi Santoso",
            "id_number": "3201234567890123",
        }
        data.update(overrides)
        return data

    def test_an_explicit_null_is_accepted(self) -> None:
        serializer = VerificationSubmitSerializer(
            data=self.submit_data(birth_date=None)
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        # `validated_data` is `dict | empty` to django-stubs; the service casts it
        # the same way, so the test does too rather than asserting through Any.
        validated = cast(dict[str, Any], serializer.validated_data)
        self.assertIsNone(validated["birth_date"])

    def test_an_omitted_field_is_accepted(self) -> None:
        serializer = VerificationSubmitSerializer(data=self.submit_data())

        self.assertTrue(serializer.is_valid(), serializer.errors)
        validated = cast(dict[str, Any], serializer.validated_data)
        self.assertNotIn("birth_date", validated)


class QueueTests(VerificationApiMixin):
    def test_an_ordinary_account_cannot_read_the_queue(self) -> None:
        self.submit()

        response = self.get("/api/v1/admin/verifications/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.PERMISSION_DENIED
        )

    def test_the_queue_is_oldest_first(self) -> None:
        """A queue sorted newest-first never reaches the oldest."""
        first = self.submit()
        first_id = self.body(first)["data"]["id"]

        other = make_user()
        self.authenticate(other)
        second = self.submit()
        second_id = self.body(second)["data"]["id"]

        self.authenticate(self.admin)
        response = self.get("/api/v1/admin/verifications/")

        ids = [row["id"] for row in self.body(response)["data"]["results"]]
        self.assertEqual(ids, [first_id, second_id])

    def test_the_queue_does_not_carry_the_identity_number(self) -> None:
        """A listing with national IDs can be scraped in one request.

        The number is in E-08, which the claiming Admin reads one submission at a
        time — that separation is the whole point of the E-07/E-08 pair.
        """
        self.submit()

        self.authenticate(self.admin)
        response = self.get("/api/v1/admin/verifications/")

        row = self.body(response)["data"]["results"][0]
        self.assertNotIn("id_number", row)
        self.assertEqual(row["user"]["email"], self.user.email)
        self.assertEqual(row["document_type"], "ktp")
        self.assertEqual(row["document_state"], "retained")

    def test_the_queue_reports_the_claim_state(self) -> None:
        self.submit()
        submission = VerificationSubmission.objects.get()
        self.authenticate(self.admin)
        self.post(f"/api/v1/admin/verifications/{submission.id}/claim/")

        row = self.body(self.get("/api/v1/admin/verifications/"))["data"]["results"][0]

        self.assertEqual(row["claimed_by"]["id"], str(self.admin.id))
        self.assertIsNotNone(row["claim_expires_at"])

    def test_an_unclaimed_submission_reports_no_claim(self) -> None:
        self.submit()

        self.authenticate(self.admin)
        row = self.body(self.get("/api/v1/admin/verifications/"))["data"]["results"][0]

        self.assertIsNone(row["claimed_by"])
        self.assertIsNone(row["claimed_at"])

    def test_an_unknown_status_is_refused(self) -> None:
        self.authenticate(self.admin)

        response = self.get("/api/v1/admin/verifications/?status=whatever")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.INVALID_QUERY_PARAMETERS
        )


class DecisionTests(VerificationApiMixin):
    def setUp(self) -> None:
        super().setUp()
        response = self.submit()
        self.submission_id = self.body(response)["data"]["id"]

    def approve(self, *, name_matches_document: bool = True) -> HttpResponse:
        self.authenticate(self.admin)
        return self.post(
            f"/api/v1/admin/verifications/{self.submission_id}/approve/",
            {"name_matches_document": name_matches_document},
        )

    def reject(
        self, reason: str = "The document did not match the name"
    ) -> HttpResponse:
        self.authenticate(self.admin)
        return self.post(
            f"/api/v1/admin/verifications/{self.submission_id}/reject/",
            {"reason": reason},
        )

    def test_an_admin_approving_verifies_the_account(self) -> None:
        response = self.approve()

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.verification_status, VerificationStatus.VERIFIED)
        submission = VerificationSubmission.objects.get(pk=self.submission_id)
        self.assertEqual(submission.status, VerificationDecision.APPROVED)
        self.assertEqual(submission.reviewed_by, self.admin)
        self.assertIsNotNone(submission.reviewed_at)

    def test_approving_twice_is_harmless(self) -> None:
        """A double-click should not produce an error or a second decision."""
        self.approve()
        second = self.approve()

        self.assertEqual(second.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.verification_status, VerificationStatus.VERIFIED)

    def test_a_verified_account_can_then_publish(self) -> None:
        """The point of the whole feature: the gate opens."""
        from apps.quests.tests.helpers import fund, publish_body

        fund(self.user, "1000000")
        self.approve()

        # `force_authenticate` hands the view this in-memory object, while a real
        # request reloads the row through the authentication layer. Refreshing
        # reproduces that, so the assertion is about the gate rather than about
        # a stale attribute on a test fixture.
        self.user.refresh_from_db()
        self.authenticate(self.user)
        response = self.post("/api/v1/quests/", publish_body(minimum_level=1))

        self.assertEqual(response.status_code, 201)

    def test_rejecting_records_the_reason_and_the_standing(self) -> None:
        response = self.reject("The name did not match the identity number")

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.verification_status, VerificationStatus.REJECTED)
        submission = VerificationSubmission.objects.get(pk=self.submission_id)
        self.assertEqual(
            submission.rejection_reason,
            "The name did not match the identity number",
        )

    def test_a_rejection_without_a_reason_is_refused(self) -> None:
        """ "Rejected" with no reason leaves nothing to correct."""
        response = self.reject(reason="")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.VERIFICATION_REJECTION_REASON_REQUIRED,
        )
        self.user.refresh_from_db()
        self.assertEqual(
            self.user.verification_status, VerificationStatus.PENDING_REVIEW
        )

    def test_a_decided_submission_cannot_be_reversed(self) -> None:
        self.approve()

        response = self.reject()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.VERIFICATION_ALREADY_DECIDED,
        )
        submission = VerificationSubmission.objects.get(pk=self.submission_id)
        self.assertEqual(submission.status, VerificationDecision.APPROVED)

    def test_an_ordinary_account_cannot_decide(self) -> None:
        self.authenticate(self.user)

        response = self.post(
            f"/api/v1/admin/verifications/{self.submission_id}/approve/",
            {"name_matches_document": True},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.PERMISSION_DENIED
        )
        self.user.refresh_from_db()
        self.assertEqual(
            self.user.verification_status, VerificationStatus.PENDING_REVIEW
        )

    def test_an_unknown_submission_is_not_found(self) -> None:
        self.authenticate(self.admin)

        response = self.post(
            "/api/v1/admin/verifications/00000000-0000-4000-8000-000000000000/approve/",
            {"name_matches_document": True},
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.VERIFICATION_NOT_FOUND
        )

    def test_a_suspended_admin_cannot_decide(self) -> None:
        self.admin.account_status = AccountStatus.SUSPENDED
        self.admin.save()

        response = self.approve()

        self.assertIn(response.status_code, (401, 403))


class RoleTests(VerificationApiMixin):
    def test_a_demoted_admin_loses_access_immediately(self) -> None:
        """The role is read from the row, not the token, so this holds."""
        self.submit()
        self.authenticate(self.admin)

        self.admin.role = Role.USER
        self.admin.save()

        response = self.get("/api/v1/admin/verifications/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.PERMISSION_DENIED
        )

    def test_the_own_profile_reports_the_role(self) -> None:
        self.authenticate(self.admin)

        response = self.get("/api/v1/users/me/")

        self.assertEqual(self.body(response)["data"]["role"], "admin")

    def test_another_accounts_profile_does_not(self) -> None:
        """Who is an admin is not something a stranger needs to learn."""
        response = self.get(f"/api/v1/users/{self.admin.id}/")

        self.assertNotIn("role", self.body(response)["data"])

    def test_the_account_list_does_not_expose_roles(self) -> None:
        response = self.get("/api/v1/users/")

        for row in self.body(response)["data"]["results"]:
            self.assertNotIn("role", row)


class SetRoleCommandTests(ThrottleIsolatedTestCase):
    def run_command(self, *args: str) -> None:
        call_command("set_role", *args, stdout=StringIO())

    def test_the_command_grants_the_role(self) -> None:
        user = make_user()

        self.run_command(user.email)

        user.refresh_from_db()
        self.assertEqual(user.role, Role.ADMIN)

    def test_the_command_revokes_the_role(self) -> None:
        user = make_user(role=Role.ADMIN)

        self.run_command(user.email, "--revoke")

        user.refresh_from_db()
        self.assertEqual(user.role, Role.USER)

    def test_an_unknown_email_is_refused(self) -> None:
        with self.assertRaises(CommandError):
            self.run_command("nobody@questly.app")


class ThrottleRateSettingTests(ThrottleIsolatedTestCase):
    """The rates are overridable, and a bad override fails at startup."""

    def load_rates(self, env_value: str) -> tuple[int, str]:
        import os
        import subprocess
        import sys

        env = {
            k: v for k, v in os.environ.items() if not k.startswith("DJANGO_THROTTLE_")
        }
        # The subject is `config.settings`, and `manage.py test` exports the
        # suite's module into the environment this subprocess inherits.
        env["DJANGO_SETTINGS_MODULE"] = "config.settings"
        env["DJANGO_SECRET_KEY"] = "subprocess-not-a-real-secret"
        env["DJANGO_THROTTLE_LOGIN"] = env_value

        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import django, json;"
                "django.setup();"
                "from django.conf import settings;"
                "print(json.dumps(settings.REST_FRAMEWORK"
                "['DEFAULT_THROTTLE_RATES']['login']))",
            ],
            capture_output=True,
            text=True,
            env=env,
            cwd=str(self.settings_dir()),
        )
        return result.returncode, (result.stdout or result.stderr).strip()

    @staticmethod
    def settings_dir() -> Any:
        from django.conf import settings

        return settings.BASE_DIR

    def test_a_valid_override_is_used(self) -> None:
        code, value = self.load_rates("5/day")

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(value), "5/day")

    def test_a_malformed_override_fails_at_startup(self) -> None:
        """A typo in an environment variable should not surface as a 500 later."""
        code, output = self.load_rates("5 per day")

        self.assertNotEqual(code, 0)
        self.assertIn("DJANGO_THROTTLE_LOGIN", output)
