"""Retention: the deadline is a promise, and this is what keeps it.

`retention_until` is written when a reviewer decides. Nothing else in the system
reads it, so if this purge does not run the document is kept forever — which
satisfies neither Pasal 21 (state the period) nor Pasal 43 (delete it) of UU
27/2022.

The tests are mostly about what must *not* be deleted: an undecided submission has
no deadline at all, and a decision made today must not be purged tomorrow.
"""

import uuid
from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.audit.models import AuditAction, AuditLog
from apps.users.models import VerificationSubmission
from apps.users.services import documents
from apps.users.services.verification import due_for_purge, purge_expired_documents
from apps.users.tests.test_documents import UploadFile, image_bytes
from config.testing_storage import TEST_BUCKET, TEST_REGION, private_bucket

STORAGE_OVERRIDES = {
    "KTP_BUCKET_NAME": TEST_BUCKET,
    "AWS_ACCESS_KEY_ID": "testing",
    "AWS_SECRET_ACCESS_KEY": "testing",
    "AWS_S3_ENDPOINT_URL": None,
    "AWS_S3_REGION_NAME": TEST_REGION,
    "AWS_S3_ADDRESSING_STYLE": "virtual",
}


@override_settings(**STORAGE_OVERRIDES)
class RetentionTests(TestCase):
    def setUp(self) -> None:
        from apps.users.tests.test_verification import make_user

        self.user = make_user()

    def a_submission(self, *, retention_until, key: str | None = None):
        if key is None:
            document = documents.validate_document(UploadFile(image_bytes()))
            key = documents.object_key(self.user.id, uuid.uuid4(), "jpg")
            documents.store_document(key, document)
        return VerificationSubmission.objects.create(
            user=self.user,
            legal_name="Rani Puspita",
            id_number="3201234567890123",
            object_key=key,
            retention_until=retention_until,
            status="approved",
        )

    def test_an_expired_document_is_purged(self) -> None:
        with private_bucket():
            submission = self.a_submission(
                retention_until=timezone.now() - timedelta(days=1)
            )
            key = submission.object_key

            purged = purge_expired_documents()

            self.assertEqual([s.id for s in purged], [submission.id])
            self.assertFalse(documents.ktp_storage().exists(key))

    def test_the_row_survives_the_purge(self) -> None:
        with private_bucket():
            submission = self.a_submission(
                retention_until=timezone.now() - timedelta(days=1)
            )

            purge_expired_documents()

            submission.refresh_from_db()
            # The decision is history and stays; the image is data and goes.
            self.assertEqual(submission.status, "approved")
            self.assertEqual(submission.document_state, "purged")
            self.assertEqual(submission.object_key, "")

    def test_the_purge_is_audited(self) -> None:
        with private_bucket():
            submission = self.a_submission(
                retention_until=timezone.now() - timedelta(days=1)
            )

            purge_expired_documents()

            entry = AuditLog.objects.get(action=AuditAction.KTP_DOCUMENT_PURGED)
            self.assertEqual(entry.object_id, submission.id)
            self.assertEqual(entry.actor_label, "system:retention")
            self.assertIsNone(entry.actor)

    def test_a_document_inside_its_period_is_left_alone(self) -> None:
        with private_bucket():
            submission = self.a_submission(
                retention_until=timezone.now() + timedelta(days=1)
            )

            self.assertEqual(purge_expired_documents(), [])
            submission.refresh_from_db()
            self.assertEqual(submission.document_state, "retained")
            self.assertTrue(documents.ktp_storage().exists(submission.object_key))

    def test_an_undecided_submission_is_never_purged(self) -> None:
        # No decision means no deadline, and the pending sweep owns that case.
        with private_bucket():
            submission = self.a_submission(retention_until=None)

            self.assertEqual(due_for_purge().count(), 0)
            self.assertEqual(purge_expired_documents(), [])
            submission.refresh_from_db()
            self.assertTrue(submission.object_key)

    def test_a_purged_row_is_not_purged_twice(self) -> None:
        with private_bucket():
            submission = self.a_submission(
                retention_until=timezone.now() - timedelta(days=1)
            )
            purge_expired_documents()

            self.assertEqual(purge_expired_documents(), [])
            self.assertEqual(
                AuditLog.objects.filter(action=AuditAction.KTP_DOCUMENT_PURGED).count(),
                1,
            )
            submission.refresh_from_db()
            self.assertEqual(submission.document_state, "purged")

    def test_a_submission_with_no_object_is_not_a_purge_target(self) -> None:
        # Made before storage existed: there is no image, so there is nothing to
        # delete and no audit entry to write.
        with private_bucket():
            self.a_submission(
                retention_until=timezone.now() - timedelta(days=1), key=""
            )

            self.assertEqual(purge_expired_documents(), [])

    def test_a_failed_delete_leaves_the_object_for_the_orphan_sweep(self) -> None:
        # `delete_document` tolerates a failure, so the row is marked purged even
        # when the bucket was unreachable. The object then has no reference, which
        # is exactly what the orphan sweep looks for: a failed delete degrades to
        # a deferred one rather than to a silent leak.
        with private_bucket():
            submission = self.a_submission(
                retention_until=timezone.now() - timedelta(days=1)
            )
            key = submission.object_key

            with override_settings(AWS_S3_ENDPOINT_URL="http://127.0.0.1:1"):
                purge_expired_documents()

            submission.refresh_from_db()
            self.assertEqual(submission.document_state, "purged")

            from django.conf import settings

            later = timezone.now() + timedelta(
                hours=settings.ORPHAN_OBJECT_MAX_AGE_HOURS + 1
            )
            self.assertIn(key, documents.orphan_objects(now=later))
