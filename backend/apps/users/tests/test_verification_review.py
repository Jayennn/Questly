"""The review process: claiming, the detail read, retention, and stale expiry.

What these pin down is the authorization model, not the storage: the claim is what
lets one Admin read one identity document, and an Admin without it is refused. That
is the contract's R-10, and it is the only thing standing between a review queue and
a scraped set of national IDs.
"""

from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.audit.models import AuditAction, AuditLog
from apps.users.enums import Role, VerificationDecision, VerificationStatus
from apps.users.models import ReviewClaim, VerificationSubmission
from apps.users.selectors import read_submission
from apps.users.services import (
    claim,
    expire_stale,
    retention_policy,
    stale_pending,
    submit,
)
from apps.users.services.verification import approve, reject
from config.errors import ErrorCode, ServiceError
from config.testing_storage import TEST_BUCKET, TEST_REGION, private_bucket

from .test_verification import VerificationApiMixin, make_user


def make_admin():
    return make_user(role=Role.ADMIN)


def make_applicant():
    return make_user()


def submit_for(user):
    from .test_documents import UploadFile, image_bytes

    return submit(
        user,
        {
            "document_type": "ktp",
            "legal_name": "Rani Puspita",
            "id_number": "3201234567890123",
            "file": UploadFile(image_bytes(), name="ktp.jpg"),
        },
    )


@override_settings(
    KTP_BUCKET_NAME=TEST_BUCKET,
    AWS_ACCESS_KEY_ID="testing",
    AWS_SECRET_ACCESS_KEY="testing",
    AWS_S3_ENDPOINT_URL=None,
    AWS_S3_REGION_NAME=TEST_REGION,
    AWS_S3_ADDRESSING_STYLE="virtual",
)
class StorageBackedTestCase(TestCase):
    """A test whose fixtures write an identity document.

    `submit()` stores the object before the row, so every test that submits needs
    a bucket. Entered once per test rather than decorated onto each class.
    """

    def setUp(self) -> None:
        super().setUp()
        self.enterContext(private_bucket())


class ClaimTests(StorageBackedTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.admin = make_admin()
        self.other = make_admin()
        self.other.email = "admin2@questly.app"
        self.other.username = "admin2"
        self.other.phone_number = "+628111000003"
        self.other.save()
        self.submission = submit_for(make_applicant())

    def test_an_admin_claims_a_pending_submission(self) -> None:
        row = claim(self.admin, self.submission.id)

        self.assertEqual(row.admin, self.admin)
        self.assertGreater(row.expires_at, timezone.now())

    def test_a_second_admin_cannot_take_a_live_claim(self) -> None:
        claim(self.admin, self.submission.id)

        with self.assertRaises(ServiceError) as caught:
            claim(self.other, self.submission.id)

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.VERIFICATION_CLAIMED_BY_OTHER)

    def test_the_holder_is_not_disclosed(self) -> None:
        claim(self.admin, self.submission.id)

        with self.assertRaises(ServiceError) as caught:
            claim(self.other, self.submission.id)

        # Naming the holder would tell one Admin who else is working, which is
        # not theirs to know.
        self.assertNotIn(self.admin.username, caught.exception.message)

    def test_the_same_admin_may_renew(self) -> None:
        first = claim(self.admin, self.submission.id)
        expires = first.expires_at

        second = claim(self.admin, self.submission.id)

        self.assertEqual(first.id, second.id)
        self.assertGreaterEqual(second.expires_at, expires)

    def test_an_expired_claim_can_be_taken_by_another_admin(self) -> None:
        row = claim(self.admin, self.submission.id)
        row.expires_at = timezone.now() - timedelta(minutes=1)
        row.save(update_fields=["expires_at"])

        taken = claim(self.other, self.submission.id)

        self.assertEqual(taken.admin, self.other)

    def test_a_decided_submission_cannot_be_claimed(self) -> None:
        approve(self.admin, self.submission.id, name_matches_document=True)

        with self.assertRaises(ServiceError) as caught:
            claim(self.admin, self.submission.id)

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.VERIFICATION_ALREADY_DECIDED)

    def test_an_unknown_submission_is_not_found(self) -> None:
        import uuid

        with self.assertRaises(ServiceError) as caught:
            claim(self.admin, uuid.uuid4())

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.VERIFICATION_NOT_FOUND)

    def test_the_claim_is_audited(self) -> None:
        claim(self.admin, self.submission.id)

        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditAction.VERIFICATION_REVIEW_CLAIMED,
                object_id=self.submission.id,
            ).exists()
        )

    def test_a_decision_releases_the_claim(self) -> None:
        claim(self.admin, self.submission.id)

        approve(self.admin, self.submission.id, name_matches_document=True)

        self.assertFalse(
            ReviewClaim.objects.filter(submission=self.submission).exists()
        )


class DetailReadTests(StorageBackedTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.admin = make_admin()
        self.submission = submit_for(make_applicant())

    def test_the_claiming_admin_reads_the_full_identity_number(self) -> None:
        claim(self.admin, self.submission.id)

        submission = read_submission(self.submission.id, reviewer=self.admin)

        self.assertEqual(submission.id_number, "3201234567890123")

    def test_an_admin_without_the_claim_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            read_submission(self.submission.id, reviewer=self.admin)

        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(caught.exception.code, ErrorCode.VERIFICATION_NOT_CLAIMED)

    def test_an_expired_claim_no_longer_authorizes(self) -> None:
        row = claim(self.admin, self.submission.id)
        row.expires_at = timezone.now() - timedelta(minutes=1)
        row.save(update_fields=["expires_at"])

        with self.assertRaises(ServiceError) as caught:
            read_submission(self.submission.id, reviewer=self.admin)

        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(caught.exception.code, ErrorCode.VERIFICATION_NOT_CLAIMED)

    def test_an_internal_read_needs_no_claim(self) -> None:
        self.assertEqual(read_submission(self.submission.id).id, self.submission.id)

    def test_an_unknown_submission_is_not_found(self) -> None:
        import uuid

        with self.assertRaises(ServiceError) as caught:
            read_submission(uuid.uuid4())

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.VERIFICATION_NOT_FOUND)


class DecisionTests(StorageBackedTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.admin = make_admin()
        self.applicant = make_applicant()
        self.submission = submit_for(self.applicant)

    def test_an_approval_records_the_name_check_and_the_retention_deadline(
        self,
    ) -> None:
        approve(self.admin, self.submission.id, name_matches_document=True)

        self.submission.refresh_from_db()
        self.assertTrue(self.submission.name_matches_document)
        self.assertIsNotNone(self.submission.retention_until)
        # Five years from the decision, which is the configured period.
        self.assertGreater(
            self.submission.retention_until,
            timezone.now() + timedelta(days=364 * 5),
        )

    def test_an_approval_that_says_the_name_did_not_match_is_refused(self) -> None:
        # Recording a failed comparison and approving anyway would store a check
        # that failed, and the withdrawal rule rests on this flag.
        with self.assertRaises(ServiceError) as caught:
            approve(self.admin, self.submission.id, name_matches_document=False)

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.VALIDATION_ERROR)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, VerificationDecision.PENDING)

    def test_a_rejection_may_leave_the_name_check_unanswered(self) -> None:
        # A blurred photograph means nobody compared the names, and the flag must
        # not claim they did.
        reject(self.admin, self.submission.id, "The photograph is unreadable.")

        self.submission.refresh_from_db()
        self.assertIsNone(self.submission.name_matches_document)
        self.assertIsNotNone(self.submission.retention_until)

    def test_a_rejection_may_record_that_the_names_differed(self) -> None:
        reject(
            self.admin,
            self.submission.id,
            "The name does not match the identity document.",
            name_matches_document=False,
        )

        self.submission.refresh_from_db()
        self.assertFalse(self.submission.name_matches_document)

    @override_settings(KTP_RETENTION_YEARS=1)
    def test_the_retention_period_comes_from_settings(self) -> None:
        approve(self.admin, self.submission.id, name_matches_document=True)

        self.submission.refresh_from_db()
        self.assertLess(
            self.submission.retention_until,
            timezone.now() + timedelta(days=367),
        )


class RetentionPolicyTests(StorageBackedTestCase):
    def test_the_policy_reports_the_configured_numbers(self) -> None:
        policy = retention_policy()

        self.assertEqual(policy["decision_status"], "locked")
        self.assertEqual(policy["policy"], "retain_after_decision")
        self.assertEqual(policy["retention_years"], 5)
        self.assertEqual(policy["pending_max_age_hours"], 168)
        self.assertEqual(policy["document_state"], "retained")

    def test_the_metadata_list_is_the_contracts(self) -> None:
        self.assertEqual(
            retention_policy()["metadata_retained"],
            [
                "document_type",
                "status",
                "submitted_at",
                "reviewed_at",
                "reviewed_by",
                "rejection_reason",
            ],
        )

    def test_identifying_fields_are_not_listed_as_retained_metadata(self) -> None:
        """The list names the decision record, not the identity data.

        `metadata_retained` is the contract's list of lifecycle fields a client
        may describe as kept. It excludes the identifying values — the legal
        name, the national ID number, and the date of birth added with the
        submission form — even though the row keeps all three after the image is
        purged. Adding one of them alone would name a single identity field while
        hiding the two more sensitive ones, which describes the retained data
        worse than the shorter list does.
        """
        retained = retention_policy()["metadata_retained"]

        for identifying in ("legal_name", "id_number", "birth_date"):
            with self.subTest(field=identifying):
                self.assertNotIn(identifying, retained)


class StaleSubmissionTests(StorageBackedTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.admin = make_admin()
        self.applicant = make_applicant()
        self.submission = submit_for(self.applicant)

    def age(self, hours: int) -> None:
        VerificationSubmission.objects.filter(id=self.submission.id).update(
            submitted_at=timezone.now() - timedelta(hours=hours)
        )

    def test_a_fresh_submission_is_not_due(self) -> None:
        escalate, expire = stale_pending()

        self.assertEqual(escalate.count(), 0)
        self.assertEqual(expire.count(), 0)

    def test_a_submission_past_the_window_is_escalated_but_not_expired(
        self,
    ) -> None:
        self.age(170)

        escalate, expire = stale_pending()

        self.assertEqual(escalate.count(), 1)
        self.assertEqual(expire.count(), 0)

    def test_a_submission_past_twice_the_window_expires(self) -> None:
        self.age(340)

        _, expire = stale_pending()

        self.assertEqual(expire.count(), 1)

    def test_expiring_returns_the_account_to_unverified(self) -> None:
        self.age(340)

        expired = expire_stale()

        self.assertEqual(len(expired), 1)
        self.submission.refresh_from_db()
        self.applicant.refresh_from_db()
        self.assertEqual(self.submission.status, VerificationDecision.EXPIRED)
        # Otherwise the account sits at `pending_review` forever — a lock with no
        # key, because `pending_review` can neither publish nor withdraw.
        self.assertEqual(
            self.applicant.verification_status, VerificationStatus.UNVERIFIED
        )

    def test_an_expired_submission_does_not_block_resubmission(self) -> None:
        self.age(340)
        expire_stale()

        again = submit_for(self.applicant)

        self.assertEqual(again.status, VerificationDecision.PENDING)

    def test_a_decided_submission_is_not_expired(self) -> None:
        approve(self.admin, self.submission.id, name_matches_document=True)
        self.age(340)

        self.assertEqual(expire_stale(), [])

    def test_the_expiry_is_audited_without_a_human_actor(self) -> None:
        self.age(340)

        expire_stale()

        entry = AuditLog.objects.filter(action=AuditAction.VERIFICATION_EXPIRED).first()
        self.assertIsNotNone(entry)
        assert entry is not None
        self.assertIsNone(entry.actor)
        self.assertEqual(entry.actor_label, "system")

    def test_the_rejection_reason_explains_the_expiry(self) -> None:
        self.age(340)

        expire_stale()

        self.submission.refresh_from_db()
        self.assertIn("submit again", self.submission.rejection_reason)

    def test_an_expired_submission_cannot_be_claimed(self) -> None:
        self.age(340)
        expire_stale()

        with self.assertRaises(ServiceError) as caught:
            claim(self.admin, self.submission.id)

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.VERIFICATION_ALREADY_DECIDED)


class ClaimEndpointTests(VerificationApiMixin):
    def setUp(self) -> None:
        super().setUp()
        # `submit()` returns the response, not the id: the body carries it.
        self.submission_id = self.body(self.submit())["data"]["id"]

    def test_claiming_returns_the_lease(self) -> None:
        self.authenticate(self.admin)

        response = self.post(f"/api/v1/admin/verifications/{self.submission_id}/claim/")

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["claim"]["verification_id"], str(self.submission_id))
        self.assertEqual(data["submission"]["status"], "pending")

    def test_claiming_does_not_decide(self) -> None:
        self.authenticate(self.admin)
        self.post(f"/api/v1/admin/verifications/{self.submission_id}/claim/")

        submission = VerificationSubmission.objects.get(pk=self.submission_id)
        self.assertEqual(submission.status, VerificationDecision.PENDING)

    def test_the_detail_read_returns_the_full_number_and_the_policy(self) -> None:
        self.authenticate(self.admin)
        self.post(f"/api/v1/admin/verifications/{self.submission_id}/claim/")

        response = self.get(f"/api/v1/admin/verifications/{self.submission_id}/")

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["id_number"], "3201234567890123")
        self.assertEqual(data["retention"]["retention_years"], 5)
        # A signed URL, not a bucket URL: the object is private and this is the
        # only way in.
        self.assertIn("X-Amz-Signature", data["document_url"])
        self.assertIsNotNone(data["document_url_expires_at"])
        self.assertIsNone(data["document_url_note"])

    def test_the_reviewer_sees_the_date_of_birth(self) -> None:
        """The reviewer is the one who compares the typed date to the card.

        A field stored but never shown to the reviewer would be data collected
        for no purpose — and this is the read where it has to appear.
        """
        applicant = make_user()
        self.authenticate(applicant)
        submission_id = self.body(self.submit(birth_date="1990-02-28"))["data"]["id"]

        self.authenticate(self.admin)
        self.post(f"/api/v1/admin/verifications/{submission_id}/claim/")
        data = self.body(self.get(f"/api/v1/admin/verifications/{submission_id}/"))[
            "data"
        ]

        self.assertEqual(data["birth_date"], "1990-02-28")

    def test_issuing_a_document_url_is_audited(self) -> None:
        # The fact is recorded, the URL never is: a signed URL is a bearer token
        # for one identity document.
        self.authenticate(self.admin)
        self.post(f"/api/v1/admin/verifications/{self.submission_id}/claim/")

        self.get(f"/api/v1/admin/verifications/{self.submission_id}/")

        entry = AuditLog.objects.filter(action=AuditAction.KTP_DOCUMENT_VIEWED).first()
        self.assertIsNotNone(entry)
        assert entry is not None
        self.assertEqual(entry.actor, self.admin)
        self.assertNotIn("X-Amz-Signature", str(entry.metadata))

    def test_the_detail_read_without_the_claim_issues_no_url(self) -> None:
        self.authenticate(self.admin)

        response = self.get(f"/api/v1/admin/verifications/{self.submission_id}/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.VERIFICATION_NOT_CLAIMED
        )
        self.assertFalse(
            AuditLog.objects.filter(action=AuditAction.KTP_DOCUMENT_VIEWED).exists()
        )

    def test_the_detail_read_without_a_claim_is_forbidden(self) -> None:
        self.authenticate(self.admin)

        response = self.get(f"/api/v1/admin/verifications/{self.submission_id}/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.VERIFICATION_NOT_CLAIMED
        )

    def test_an_ordinary_account_cannot_claim(self) -> None:
        self.authenticate(self.user)

        response = self.post(f"/api/v1/admin/verifications/{self.submission_id}/claim/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.PERMISSION_DENIED
        )

    def test_the_my_verification_read_reports_the_policy(self) -> None:
        self.authenticate(self.user)

        data = self.body(self.get("/api/v1/users/me/verification/"))["data"]

        self.assertEqual(data["verification_status"], "pending_review")
        self.assertEqual(data["account_status"], "active")
        self.assertEqual(data["retention"]["policy"], "retain_after_decision")
