"""Profile photos: upload, replace, remove, and who may read one.

The tests that touch storage use `moto`, like the identity-document tests: an
upload endpoint whose tests never write a bucket is an endpoint whose wiring
nobody has exercised.
"""

import io
from datetime import timedelta
from typing import Any, cast

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponse
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.users.models import User
from apps.users.services import avatars
from config.errors import ErrorCode
from config.testing_storage import TEST_REGION, private_bucket

from .helpers import PASSWORD, ApiTestMixin

AVATAR_BUCKET = "questly-avatar-test"
STORAGE_OVERRIDES = {
    "AVATAR_BUCKET_NAME": AVATAR_BUCKET,
    "AWS_ACCESS_KEY_ID": "testing",
    "AWS_SECRET_ACCESS_KEY": "testing",
    "AWS_S3_ENDPOINT_URL": None,
    "AWS_S3_REGION_NAME": TEST_REGION,
    "AWS_S3_ADDRESSING_STYLE": "virtual",
}


def image_bytes(*, fmt: str = "JPEG", size: tuple[int, int] = (256, 256)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (5, 109, 255)).save(buffer, format=fmt)
    return buffer.getvalue()


def upload(name: str = "avatar.jpg", data: bytes | None = None) -> SimpleUploadedFile:
    return SimpleUploadedFile(
        name, data if data is not None else image_bytes(), content_type="image/jpeg"
    )


@override_settings(**STORAGE_OVERRIDES)
class AvatarApiTests(ApiTestMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = User.objects.create(
            username="hero",
            email="hero@questly.app",
            phone_number="+6280000000001",
            password=make_password(PASSWORD),
            is_email_verified=True,
        )
        self.other = User.objects.create(
            username="rival",
            email="rival@questly.app",
            phone_number="+6280000000002",
            password=make_password(PASSWORD),
            is_email_verified=True,
        )
        self.use(self.login())

    def send(self, file: SimpleUploadedFile | None) -> HttpResponse:
        payload: dict[str, Any] = {} if file is None else {"file": file}
        return cast(
            HttpResponse,
            self.api.post("/api/v1/users/me/avatar/", payload, format="multipart"),
        )

    def test_upload_attaches_a_photo_and_returns_a_signed_url(self) -> None:
        with private_bucket(AVATAR_BUCKET):
            response = self.send(upload())

            self.assertEqual(response.status_code, 200)
            data = self.body(response)["data"]
            self.assertIn("X-Amz-Signature", data["photo_url"])
            self.user.refresh_from_db()
            self.assertTrue(self.user.avatar_key.startswith(f"avatar/{self.user.id}/"))

    def test_upload_requires_a_file(self) -> None:
        response = self.send(None)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.VALIDATION_ERROR
        )

    def test_upload_rejects_a_non_image(self) -> None:
        with private_bucket(AVATAR_BUCKET):
            response = self.send(
                SimpleUploadedFile(
                    "notes.jpg", b"not an image", content_type="image/jpeg"
                )
            )

            self.assertEqual(response.status_code, 415)
            self.assertEqual(
                self.body(response)["error"]["code"], ErrorCode.DOCUMENT_UNREADABLE
            )

    def test_upload_rejects_an_unsupported_format(self) -> None:
        with private_bucket(AVATAR_BUCKET):
            response = self.send(
                SimpleUploadedFile(
                    "avatar.gif", image_bytes(fmt="GIF"), content_type="image/gif"
                )
            )

            self.assertEqual(response.status_code, 415)
            self.assertEqual(
                self.body(response)["error"]["code"],
                ErrorCode.DOCUMENT_FORMAT_UNSUPPORTED,
            )

    @override_settings(AVATAR_MAX_BYTES=100)
    def test_upload_rejects_a_file_over_the_limit(self) -> None:
        with private_bucket(AVATAR_BUCKET):
            response = self.send(upload())

            self.assertEqual(response.status_code, 413)
            self.assertEqual(
                self.body(response)["error"]["code"], ErrorCode.DOCUMENT_TOO_LARGE
            )

    def test_upload_rejects_a_tiny_image(self) -> None:
        with private_bucket(AVATAR_BUCKET):
            response = self.send(
                SimpleUploadedFile(
                    "small.jpg",
                    image_bytes(size=(32, 32)),
                    content_type="image/jpeg",
                )
            )

            self.assertEqual(response.status_code, 415)
            self.assertEqual(
                self.body(response)["error"]["code"], ErrorCode.DOCUMENT_TOO_SMALL
            )

    def test_replacing_a_photo_deletes_the_previous_object(self) -> None:
        with private_bucket(AVATAR_BUCKET):
            self.send(upload())
            self.user.refresh_from_db()
            previous = self.user.avatar_key

            with self.captureOnCommitCallbacks(execute=True):
                response = self.send(upload("second.jpg"))

            self.assertEqual(response.status_code, 200)
            self.user.refresh_from_db()
            self.assertNotEqual(self.user.avatar_key, previous)
            self.assertFalse(avatars.avatar_storage().exists(previous))

    def test_delete_removes_the_photo(self) -> None:
        with private_bucket(AVATAR_BUCKET):
            self.send(upload())
            self.user.refresh_from_db()
            key = self.user.avatar_key

            with self.captureOnCommitCallbacks(execute=True):
                response = cast(
                    HttpResponse,
                    self.api.delete("/api/v1/users/me/avatar/", {}, format="json"),
                )

            self.assertEqual(response.status_code, 200)
            self.assertIsNone(self.body(response)["data"]["photo_url"])
            self.user.refresh_from_db()
            self.assertEqual(self.user.avatar_key, "")
            self.assertFalse(avatars.avatar_storage().exists(key))

    def test_delete_without_a_photo_is_not_an_error(self) -> None:
        response = cast(
            HttpResponse,
            self.api.delete("/api/v1/users/me/avatar/", {}, format="json"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(self.body(response)["data"]["photo_url"])

    def test_an_unauthenticated_caller_is_refused(self) -> None:
        self.api.credentials()

        self.assertEqual(self.send(upload()).status_code, 401)

    def test_another_account_reads_the_photo_on_the_public_profile(self) -> None:
        with private_bucket(AVATAR_BUCKET):
            self.send(upload())

            # Read as the other account: a photo only its owner can see is not
            # the "public" half the profile promises.
            self.use(self.login(self.other.email))
            data = self.body(self.get(f"/api/v1/users/{self.user.id}/"))["data"]

            self.assertIn("X-Amz-Signature", data["photo_url"])


@override_settings(**STORAGE_OVERRIDES)
class OrphanSweepTests(TestCase):
    """The residue of an avatar upload whose row never committed.

    The upload path deletes its own object when the save fails, so this sweep
    exists for the case that path cannot cover: the process dying in between. An
    avatar with no row is a photo of a person that nothing explains and that no
    screen can withdraw, which is why it cannot be left in the bucket.
    """

    def setUp(self) -> None:
        self.user = User.objects.create(
            username="hero",
            email="hero@questly.app",
            phone_number="+6280000000001",
            password=make_password(PASSWORD),
            is_email_verified=True,
        )

    def store(self) -> str:
        key = avatars.object_key(self.user.id, "jpg")
        avatars.store_avatar(key, avatars.validate_avatar(upload()))
        return key

    def past_the_orphan_bound(self) -> Any:
        """A clock far enough ahead that a just-written object counts as old."""
        return timezone.now() + timedelta(
            hours=settings.ORPHAN_OBJECT_MAX_AGE_HOURS + 1
        )

    def test_an_object_with_no_row_is_an_orphan(self) -> None:
        with private_bucket(AVATAR_BUCKET):
            key = self.store()

            self.assertEqual(
                avatars.orphan_objects(now=self.past_the_orphan_bound()), [key]
            )

    def test_an_attached_photo_is_not_an_orphan(self) -> None:
        with private_bucket(AVATAR_BUCKET):
            key = self.store()
            self.user.avatar_key = key
            self.user.save(update_fields=["avatar_key"])

            self.assertEqual(
                avatars.orphan_objects(now=self.past_the_orphan_bound()), []
            )

    def test_a_young_orphan_is_left_alone(self) -> None:
        # The row may still be committing. Deleting inside that window would
        # destroy the photo of an account whose save then succeeds.
        with private_bucket(AVATAR_BUCKET):
            self.store()

            self.assertEqual(avatars.orphan_objects(now=timezone.now()), [])

    def test_purging_deletes_the_orphan(self) -> None:
        with private_bucket(AVATAR_BUCKET):
            key = self.store()

            removed = avatars.purge_orphans(now=self.past_the_orphan_bound())

            self.assertEqual(removed, [key])
            self.assertFalse(avatars.avatar_storage().exists(key))

    def test_an_account_without_a_photo_is_not_an_orphan(self) -> None:
        # `avatar_key=""` is the "no photo" state. It must not be read as a
        # reference to an object, and it must not make the sweep raise.
        with private_bucket(AVATAR_BUCKET):
            self.assertEqual(
                avatars.orphan_objects(now=self.past_the_orphan_bound()), []
            )
