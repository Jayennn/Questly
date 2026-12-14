"""The maintenance command sweeps every bucket in one run.

The failure this pins is the one that happened: the command swept the identity
and evidence buckets and no avatar bucket, so an avatar object whose row never
committed was deleted by nothing and grew forever. A per-service test cannot see
that — only the command knows which services it asks.

The grace period is set to zero here so a just-written object is old enough to
judge; the bound itself is covered by the per-service sweep tests.
"""

from io import StringIO

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.quests.services import evidence
from apps.users.services import avatars, documents
from config.testing_storage import TEST_REGION, private_buckets

KTP_BUCKET = "questly-ktp-test"
EVIDENCE_BUCKET = "questly-evidence-test"
AVATAR_BUCKET = "questly-avatar-test"

STORAGE_OVERRIDES = {
    "KTP_BUCKET_NAME": KTP_BUCKET,
    "EVIDENCE_BUCKET_NAME": EVIDENCE_BUCKET,
    "AVATAR_BUCKET_NAME": AVATAR_BUCKET,
    "AWS_ACCESS_KEY_ID": "testing",
    "AWS_SECRET_ACCESS_KEY": "testing",
    "AWS_S3_ENDPOINT_URL": None,
    "AWS_S3_REGION_NAME": TEST_REGION,
    "AWS_S3_ADDRESSING_STYLE": "virtual",
    "ORPHAN_OBJECT_MAX_AGE_HOURS": 0,
}


@override_settings(**STORAGE_OVERRIDES)
class PurgeOrphanObjectsTests(TestCase):
    def setUp(self) -> None:
        self.out = StringIO()

    def store_one_each(self) -> dict[str, str]:
        """An object with no row, under each bucket's own key prefix."""
        keys = {
            "ktp": "ktp/6f1c1f8e-0000-4000-8000-000000000001/orphan.jpg",
            "evidence": "evidence/6f1c1f8e-0000-4000-8000-000000000002/orphan.jpg",
            "avatar": "avatar/6f1c1f8e-0000-4000-8000-000000000003/orphan.jpg",
        }
        documents.ktp_storage().save(keys["ktp"], ContentFile(b"orphan"))
        evidence.evidence_storage().save(keys["evidence"], ContentFile(b"orphan"))
        avatars.avatar_storage().save(keys["avatar"], ContentFile(b"orphan"))
        return keys

    def test_sweeps_all_three_buckets_in_one_run(self) -> None:
        with private_buckets(KTP_BUCKET, EVIDENCE_BUCKET, AVATAR_BUCKET):
            keys = self.store_one_each()

            call_command("purge_orphan_objects", stdout=self.out)

            self.assertFalse(documents.ktp_storage().exists(keys["ktp"]))
            self.assertFalse(evidence.evidence_storage().exists(keys["evidence"]))
            self.assertFalse(avatars.avatar_storage().exists(keys["avatar"]))
            output = self.out.getvalue()
            for label, key in keys.items():
                self.assertIn(f"Deleted [{label}]: {key}", output)

    def test_a_dry_run_deletes_nothing(self) -> None:
        with private_buckets(KTP_BUCKET, EVIDENCE_BUCKET, AVATAR_BUCKET):
            keys = self.store_one_each()

            call_command("purge_orphan_objects", "--dry-run", stdout=self.out)

            self.assertTrue(documents.ktp_storage().exists(keys["ktp"]))
            self.assertTrue(evidence.evidence_storage().exists(keys["evidence"]))
            self.assertTrue(avatars.avatar_storage().exists(keys["avatar"]))
            self.assertIn(
                f"Would delete [avatar]: {keys['avatar']}", self.out.getvalue()
            )
