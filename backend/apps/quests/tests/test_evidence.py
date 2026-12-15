"""E-34 / E-35: completion evidence.

Three things are being pinned down, and each is one a plausible implementation
gets wrong:

- **Who may upload.** Only the assigned Adventurer, and only while the quest is
  in progress. A Quest Giver uploading their own proof would be asserting the work
  they are meant to judge.
- **What may be uploaded.** The bytes decide, never the filename or the declared
  type: a text file named `.jpg` is refused, and an image that decodes is stored
  re-encoded so its EXIF — where a doorstep photo keeps its coordinates — is gone.
- **Who may read.** The Quest Giver and the assigned Adventurer, plus an Admin.
  An unrelated account gets `403`, and a `removed` photo is not served at all.

The tests that assert storage use `moto`, the same way the identity-document tests
do: an upload endpoint whose tests never touch a bucket is an endpoint nobody has
tested.
"""

import json
import uuid
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from itertools import count
from typing import Any, cast

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.http import HttpResponse
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import AuditAction, AuditLog
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import QuestApplication, QuestEvidence
from apps.quests.models.evidence import EvidenceModeration
from apps.quests.services import evidence
from apps.users.enums import Role, VerificationStatus
from apps.users.models import User
from apps.wallet.services import credit, hold_for_quest
from config.errors import ErrorCode
from config.testing import ThrottleIsolatedTestCase
from config.testing_storage import TEST_BUCKET, TEST_REGION, private_bucket

PASSWORD = "Password123!"
_SEQUENCE = count(1)
LEGAL_NAME = "Budi Santoso"

# A bucket for evidence, distinct from the KTP one the identity tests use. The
# settings are overridden per class so `evidence_storage()` builds against it.
EVIDENCE_BUCKET = "questly-evidence-test"


def make_user(*, role: str = Role.USER) -> User:
    index = next(_SEQUENCE)
    return User.objects.create(
        username=f"evidence{index}",
        email=f"evidence{index}@questly.app",
        phone_number=f"+62812347{index:05d}",
        password=make_password(PASSWORD),
        is_email_verified=True,
        role=role,
        verification_status=VerificationStatus.VERIFIED,
    )


def make_quest(giver: User, adventurer: User, *, status: str = QuestStatus.IN_PROGRESS):
    from apps.quests.tests.helpers import make_quest as helper_quest

    credit(giver, Decimal("1000000"), idempotency_key=f"top_up:test:{giver.id}")
    quest = helper_quest(giver)
    hold_for_quest(giver, quest)
    QuestApplication.objects.create(
        quest=quest,
        adventurer=adventurer,
        status=ApplicationStatus.ACCEPTED,
    )
    quest.status = status
    quest.save(update_fields=["status", "updated_at"])
    return quest


def image_bytes(*, fmt: str = "JPEG", size: tuple[int, int] = (800, 600)) -> bytes:
    from PIL import Image

    buffer = BytesIO()
    Image.new("RGB", size, (200, 180, 160)).save(buffer, format=fmt)
    return buffer.getvalue()


class UploadFile:
    """What DRF hands a view for an uploaded part."""

    def __init__(self, data: bytes, name: str = "proof.jpg") -> None:
        self._buffer = BytesIO(data)
        self.name = name
        self.size = len(data)

    def read(self, size: int = -1) -> bytes:
        return self._buffer.read(size)


@override_settings(
    EVIDENCE_BUCKET_NAME=EVIDENCE_BUCKET,
    KTP_BUCKET_NAME=TEST_BUCKET,
    AWS_ACCESS_KEY_ID="testing",
    AWS_SECRET_ACCESS_KEY="testing",
    AWS_S3_ENDPOINT_URL=None,
    AWS_S3_REGION_NAME=TEST_REGION,
    AWS_S3_ADDRESSING_STYLE="virtual",
)
class EvidenceApiMixin(ThrottleIsolatedTestCase):
    api: APIClient

    def setUp(self) -> None:
        self.enterContext(private_bucket(EVIDENCE_BUCKET))
        self.api = APIClient()
        self.giver = make_user()
        self.adventurer = make_user()
        self.stranger = make_user()
        self.admin = make_user(role=Role.ADMIN)
        self.quest = make_quest(self.giver, self.adventurer)
        self.authenticate(self.adventurer)

    def authenticate(self, user: User) -> None:
        self.api.force_authenticate(user)

    def upload(
        self, data: bytes | None = None, name: str = "proof.jpg"
    ) -> HttpResponse:
        return cast(
            HttpResponse,
            self.api.post(
                f"/api/v1/quests/{self.quest.id}/evidence/",
                {"file": UploadFile(data if data is not None else image_bytes(), name)},
                format="multipart",
            ),
        )

    def listing(self) -> HttpResponse:
        return cast(
            HttpResponse, self.api.get(f"/api/v1/quests/{self.quest.id}/evidence/")
        )

    def body(self, response: HttpResponse) -> dict[str, Any]:
        return cast(dict[str, Any], json.loads(response.content))

    def complete(self) -> HttpResponse:
        return cast(
            HttpResponse,
            self.api.post(
                f"/api/v1/quests/{self.quest.id}/complete/", {}, format="json"
            ),
        )


class UploadTests(EvidenceApiMixin):
    def test_the_assigned_adventurer_uploads_a_photo(self) -> None:
        response = self.upload()

        self.assertEqual(response.status_code, 201)
        data = self.body(response)["data"]["evidence"]
        self.assertEqual(data["content_type"], "image/jpeg")
        self.assertEqual(data["moderation_status"], "approved")
        # A signed URL, not a key: the bucket is private and a key would be an
        # invitation to build a URL the platform did not authorize.
        self.assertIn("X-Amz-Signature", data["url"])
        self.assertEqual(QuestEvidence.objects.filter(quest=self.quest).count(), 1)

    def test_the_object_is_stored_under_a_server_generated_key(self) -> None:
        self.upload(name="../../etc/passwd.jpg")

        row = QuestEvidence.objects.get(quest=self.quest)
        self.assertTrue(row.object_key.startswith(f"evidence/{self.quest.id}/"))
        # The uploaded filename is never part of the key.
        self.assertNotIn("passwd", row.object_key)
        self.assertNotIn("..", row.object_key)

    def test_the_upload_is_audited(self) -> None:
        self.upload()

        entry = AuditLog.objects.filter(
            action=AuditAction.QUEST_EVIDENCE_ADDED, object_id=self.quest.id
        ).first()
        self.assertIsNotNone(entry)
        assert entry is not None
        self.assertEqual(entry.actor, self.adventurer)

    def test_an_unrelated_account_cannot_upload(self) -> None:
        self.authenticate(self.stranger)

        response = self.upload()

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.EVIDENCE_FORBIDDEN
        )
        self.assertFalse(QuestEvidence.objects.filter(quest=self.quest).exists())

    def test_the_quest_giver_cannot_upload_their_own_proof(self) -> None:
        """The giver judges the work; supplying the proof would be judging itself."""
        self.authenticate(self.giver)

        response = self.upload()

        self.assertEqual(response.status_code, 403)

    def test_an_unauthenticated_caller_is_refused(self) -> None:
        self.api.force_authenticate(None)

        self.assertEqual(self.upload().status_code, 401)

    # ------------------------------------------------------------- state guards

    def test_uploading_before_the_work_starts_is_refused(self) -> None:
        self.quest.status = QuestStatus.ACCEPTED
        self.quest.save(update_fields=["status"])

        response = self.upload()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.QUEST_NOT_IN_PROGRESS
        )

    def test_uploading_after_completion_is_refused(self) -> None:
        # Adding to a submitted completion would change what the Quest Giver is
        # being asked to accept.
        self.quest.status = QuestStatus.COMPLETED
        self.quest.save(update_fields=["status"])

        response = self.upload()

        self.assertEqual(response.status_code, 409)

    def test_the_per_quest_limit_is_enforced(self) -> None:
        from django.conf import settings

        for _ in range(settings.EVIDENCE_MAX_ITEMS):
            self.assertEqual(self.upload().status_code, 201)

        response = self.upload()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.EVIDENCE_LIMIT_REACHED
        )

    # -------------------------------------------------------------- validation

    def test_a_non_image_masquerading_as_a_jpeg_is_refused(self) -> None:
        response = self.upload(b"this is not an image at all", name="proof.jpg")

        self.assertEqual(response.status_code, 415)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.DOCUMENT_UNREADABLE
        )
        self.assertFalse(QuestEvidence.objects.filter(quest=self.quest).exists())

    def test_an_unsupported_format_is_refused(self) -> None:
        # A real, decodable image in a format the contract does not accept.
        from PIL import Image

        buffer = BytesIO()
        Image.new("RGB", (800, 600), (10, 10, 10)).save(buffer, format="BMP")

        response = self.upload(buffer.getvalue(), name="proof.bmp")

        self.assertEqual(response.status_code, 415)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.DOCUMENT_FORMAT_UNSUPPORTED
        )

    @override_settings(EVIDENCE_MAX_BYTES=1024)
    def test_an_oversized_file_is_refused(self) -> None:
        response = self.upload()

        self.assertEqual(response.status_code, 413)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.DOCUMENT_TOO_LARGE
        )

    @override_settings(EVIDENCE_MIN_WIDTH=2000, EVIDENCE_MIN_HEIGHT=2000)
    def test_an_image_too_small_to_show_work_is_refused(self) -> None:
        response = self.upload()

        self.assertEqual(response.status_code, 415)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.DOCUMENT_TOO_SMALL
        )

    def test_a_missing_file_is_refused(self) -> None:
        response = cast(
            HttpResponse,
            self.api.post(
                f"/api/v1/quests/{self.quest.id}/evidence/", {}, format="multipart"
            ),
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.EVIDENCE_INVALID
        )


class ReadTests(EvidenceApiMixin):
    def setUp(self) -> None:
        super().setUp()
        self.upload()
        self.row = QuestEvidence.objects.get(quest=self.quest)

    def test_the_adventurer_reads_the_photos(self) -> None:
        response = self.listing()

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["count"], 1)
        self.assertIn("X-Amz-Signature", data["results"][0]["url"])

    @override_settings(AWS_S3_PUBLIC_ENDPOINT_URL="http://192.168.2.109:9000")
    def test_the_signed_url_uses_the_public_endpoint(self) -> None:
        # A phone reaches storage through the LAN address or `adb reverse`, not
        # the loopback the API writes through. A URL signed for `127.0.0.1`
        # renders as a broken image on the device, and its signature cannot be
        # rewritten afterwards.
        url = self.body(self.listing())["data"]["results"][0]["url"]

        self.assertTrue(url.startswith("http://192.168.2.109:9000/"))
        self.assertIn("X-Amz-Signature", url)

    def test_the_quest_giver_reads_the_photos(self) -> None:
        self.authenticate(self.giver)

        response = self.listing()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.body(response)["data"]["count"], 1)

    def test_an_admin_reads_the_photos(self) -> None:
        self.authenticate(self.admin)

        self.assertEqual(self.listing().status_code, 200)

    def test_an_unrelated_account_is_refused(self) -> None:
        self.authenticate(self.stranger)

        response = self.listing()

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.EVIDENCE_FORBIDDEN
        )

    def test_an_unauthenticated_caller_is_refused(self) -> None:
        self.api.force_authenticate(None)

        self.assertEqual(self.listing().status_code, 401)

    def test_a_removed_photo_is_not_served(self) -> None:
        self.row.moderation_status = EvidenceModeration.REMOVED
        self.row.save(update_fields=["moderation_status"])

        self.assertEqual(self.body(self.listing())["data"]["count"], 0)


class ModerationTests(EvidenceApiMixin):
    def setUp(self) -> None:
        super().setUp()
        self.upload()
        self.row = QuestEvidence.objects.get(quest=self.quest)

    def remove(
        self, *, reason: str = "Shows a person who did not consent."
    ) -> HttpResponse:
        return cast(
            HttpResponse,
            self.api.post(
                f"/api/v1/quests/{self.quest.id}/evidence/{self.row.id}/remove/",
                {"reason": reason},
                format="json",
            ),
        )

    def test_an_admin_removes_a_photo(self) -> None:
        self.authenticate(self.admin)

        response = self.remove()

        self.assertEqual(response.status_code, 200)
        self.row.refresh_from_db()
        self.assertEqual(self.row.moderation_status, EvidenceModeration.REMOVED)
        self.assertEqual(self.row.removed_by, self.admin)
        self.assertIsNotNone(self.row.removed_at)

    def test_removal_deletes_the_object(self) -> None:
        from config.storage import evidence_storage

        self.authenticate(self.admin)
        self.remove()

        self.assertFalse(evidence_storage().exists(self.row.object_key))

    def test_removal_is_audited(self) -> None:
        self.authenticate(self.admin)

        self.remove()

        entry = AuditLog.objects.filter(
            action=AuditAction.QUEST_EVIDENCE_REMOVED, object_id=self.quest.id
        ).first()
        self.assertIsNotNone(entry)
        assert entry is not None
        self.assertEqual(entry.actor, self.admin)
        self.assertEqual(entry.metadata["evidence_id"], str(self.row.id))

    def test_an_ordinary_account_cannot_remove_a_photo(self) -> None:
        response = self.remove()

        self.assertEqual(response.status_code, 403)
        self.row.refresh_from_db()
        self.assertNotEqual(self.row.moderation_status, EvidenceModeration.REMOVED)

    def test_a_short_reason_is_refused(self) -> None:
        self.authenticate(self.admin)

        response = self.remove(reason="bad")

        self.assertEqual(response.status_code, 400)
        self.assertIn("reason", self.body(response)["error"]["details"])

    def test_an_unknown_photo_is_a_404(self) -> None:
        self.authenticate(self.admin)

        response = cast(
            HttpResponse,
            self.api.post(
                f"/api/v1/quests/{self.quest.id}/evidence/"
                "00000000-0000-4000-8000-000000000000/remove/",
                {"reason": "Nothing to see here, this id is not real."},
                format="json",
            ),
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.EVIDENCE_NOT_FOUND
        )


class CompletionTests(EvidenceApiMixin):
    def test_completion_is_refused_with_no_evidence(self) -> None:
        response = self.complete()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.EVIDENCE_REQUIRED
        )
        self.quest.refresh_from_db()
        self.assertEqual(self.quest.status, QuestStatus.IN_PROGRESS)

    def test_completion_succeeds_once_a_photo_is_attached(self) -> None:
        self.assertEqual(self.upload().status_code, 201)

        response = self.complete()

        self.assertEqual(response.status_code, 200)
        self.quest.refresh_from_db()
        self.assertEqual(self.quest.status, QuestStatus.COMPLETED)

    def test_a_removed_photo_does_not_count_as_evidence(self) -> None:
        """Otherwise removing the proof would leave a completable quest."""
        self.upload()
        row = QuestEvidence.objects.get(quest=self.quest)
        self.authenticate(self.admin)
        cast(
            HttpResponse,
            self.api.post(
                f"/api/v1/quests/{self.quest.id}/evidence/{row.id}/remove/",
                {"reason": "Removed before the Adventurer completed the work."},
                format="json",
            ),
        )

        self.authenticate(self.adventurer)
        response = self.complete()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.EVIDENCE_REQUIRED
        )


class OrphanSweepTests(EvidenceApiMixin):
    """The residue of an upload whose row never committed.

    The upload path deletes its own object when the insert fails, so this sweep
    exists for the case that path cannot cover: the process dying in between. A
    photo that nothing references is still a photo of somebody's home.
    """

    def store(self) -> str:
        key = evidence.object_key(self.quest.id, uuid.uuid4(), "jpg")
        evidence._store(key, evidence._decode(UploadFile(image_bytes())))
        return key

    def past_the_orphan_bound(self) -> Any:
        return timezone.now() + timedelta(
            hours=settings.ORPHAN_OBJECT_MAX_AGE_HOURS + 1
        )

    def test_an_object_with_no_row_is_an_orphan(self) -> None:
        key = self.store()

        self.assertEqual(
            evidence.orphan_objects(now=self.past_the_orphan_bound()), [key]
        )

    def test_a_stored_photo_is_not_an_orphan(self) -> None:
        self.upload()
        row = QuestEvidence.objects.get(quest=self.quest)

        self.assertEqual(evidence.orphan_objects(now=self.past_the_orphan_bound()), [])
        self.assertTrue(evidence.evidence_storage().exists(row.object_key))

    def test_a_removed_photo_keeps_its_key_from_being_swept(self) -> None:
        # The object is already gone, but the row is the record of what was
        # removed. The sweep must not treat the key as free to reuse.
        self.upload()
        row = QuestEvidence.objects.get(quest=self.quest)
        self.authenticate(self.admin)
        self.api.post(
            f"/api/v1/quests/{self.quest.id}/evidence/{row.id}/remove/",
            {"reason": "The photo shows a person who did not consent."},
            format="json",
        )

        self.assertEqual(evidence.orphan_objects(now=self.past_the_orphan_bound()), [])

    def test_a_young_orphan_is_left_alone(self) -> None:
        # The row may still be committing. Deleting inside that window would
        # destroy a photo for a quest that then has evidence pointing nowhere.
        self.store()

        self.assertEqual(evidence.orphan_objects(now=timezone.now()), [])

    def test_purging_deletes_the_orphan(self) -> None:
        key = self.store()

        removed = evidence.purge_orphans(now=self.past_the_orphan_bound())

        self.assertEqual(removed, [key])
        self.assertFalse(evidence.evidence_storage().exists(key))
