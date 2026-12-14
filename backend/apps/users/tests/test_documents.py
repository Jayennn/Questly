"""Identity documents: validation, private storage, signed reads.

The tests that matter are the refusals. An upload endpoint is the one place a
stranger can write bytes into the platform's storage, so each rule in §3.11 is
tested as a rejection rather than a happy path: a declared type that lies, a file
too large, an image too small to read, a decompression bomb, and a key the client
does not control.

Storage runs against `moto`, so the code path is the real `S3Boto3Storage` —
presigned URL generation included — rather than a fake that could agree with the
tests and disagree with a deployment.
"""

import io
import struct
import uuid
import zlib
from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image

from apps.users.models import VerificationSubmission
from apps.users.services import documents
from config.errors import ErrorCode, ServiceError
from config.testing_storage import TEST_BUCKET, TEST_REGION, private_bucket

STORAGE_OVERRIDES = {
    "KTP_BUCKET_NAME": TEST_BUCKET,
    "AWS_ACCESS_KEY_ID": "testing",
    "AWS_SECRET_ACCESS_KEY": "testing",
    "AWS_S3_ENDPOINT_URL": None,
    "AWS_S3_REGION_NAME": TEST_REGION,
    "AWS_S3_ADDRESSING_STYLE": "virtual",
}


def image_bytes(
    *, fmt: str = "JPEG", size: tuple[int, int] = (640, 480), exif: bool = False
) -> bytes:
    """A real encoded image, optionally carrying EXIF metadata."""
    image = Image.new("RGB", size, (200, 180, 160))
    buffer = io.BytesIO()

    kwargs: dict[str, object] = {}
    if exif:
        # A minimal EXIF block. GPS rationals need `IFDRational`, so the marker is
        # the camera make: any tag proves the point, and this one is a string that
        # cannot fail to encode.
        exif_block = Image.Exif()
        exif_block[0x0112] = 1  # Orientation
        exif_block[0x010F] = "SecretCameraMaker"  # Make
        kwargs["exif"] = exif_block.tobytes()

    image.save(buffer, format=fmt, **kwargs)
    return buffer.getvalue()


def forged_png(width: int, height: int) -> bytes:
    """A PNG header claiming any size, with no pixel data behind it.

    This is the shape of a decompression bomb: a few dozen bytes that describe a
    canvas large enough to exhaust memory, and no IDAT to decode. `Pillow` reads
    the dimensions from `IHDR` at `open`, so the decision about whether to decode
    can be made without ever allocating the pixels.
    """

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IEND", b"")


class UploadFile:
    """What DRF hands a serializer for an uploaded part."""

    def __init__(self, data: bytes, name: str = "ktp.jpg") -> None:
        self._buffer = io.BytesIO(data)
        self.name = name
        self.size = len(data)

    def read(self, size: int = -1) -> bytes:
        return self._buffer.read(size)


class ValidateDocumentTests(TestCase):
    def test_a_readable_jpeg_is_accepted(self) -> None:
        result = documents.validate_document(UploadFile(image_bytes()))

        self.assertEqual(result.extension, "jpg")
        self.assertEqual(result.content_type, "image/jpeg")
        self.assertEqual((result.width, result.height), (640, 480))

    def test_a_png_is_accepted(self) -> None:
        result = documents.validate_document(
            UploadFile(image_bytes(fmt="PNG", size=(800, 600)))
        )

        self.assertEqual(result.extension, "png")

    def test_a_webp_is_accepted(self) -> None:
        result = documents.validate_document(
            UploadFile(image_bytes(fmt="WEBP", size=(700, 500)))
        )

        self.assertEqual(result.extension, "webp")

    def test_a_non_image_is_refused_as_unsupported(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            documents.validate_document(UploadFile(b"not an image at all"))

        self.assertEqual(caught.exception.status_code, 415)
        self.assertEqual(caught.exception.code, ErrorCode.DOCUMENT_UNREADABLE)

    def test_a_missing_file_is_a_validation_error(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            documents.validate_document(None)

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(
            caught.exception.code, ErrorCode.VERIFICATION_SUBMISSION_INVALID
        )

    def test_an_empty_file_is_a_validation_error(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            documents.validate_document(UploadFile(b""))

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(
            caught.exception.code, ErrorCode.VERIFICATION_SUBMISSION_INVALID
        )

    @override_settings(KTP_MAX_BYTES=100)
    def test_a_file_above_the_ceiling_is_refused_as_too_large(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            documents.validate_document(UploadFile(image_bytes()))

        # 413, not 400: the request is well-formed, the file is simply too big,
        # and a client should not resend it unchanged.
        self.assertEqual(caught.exception.status_code, 413)
        self.assertEqual(caught.exception.code, ErrorCode.DOCUMENT_TOO_LARGE)

    def test_an_image_below_the_minimum_dimensions_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            documents.validate_document(UploadFile(image_bytes(size=(320, 240))))

        self.assertEqual(caught.exception.status_code, 415)
        self.assertEqual(caught.exception.code, ErrorCode.DOCUMENT_TOO_SMALL)
        self.assertIn("too small", caught.exception.message)

    def test_the_dimension_check_uses_the_decoded_image_not_the_name(self) -> None:
        # The file claims nothing about its size; the pixels decide.
        small = image_bytes(size=(100, 100))

        with self.assertRaises(ServiceError) as caught:
            documents.validate_document(UploadFile(small, name="huge-ktp.jpg"))

        self.assertEqual(caught.exception.status_code, 415)
        self.assertEqual(caught.exception.code, ErrorCode.DOCUMENT_TOO_SMALL)

    def test_a_gif_is_refused_even_though_pillow_can_read_it(self) -> None:
        buffer = io.BytesIO()
        Image.new("RGB", (640, 480)).save(buffer, format="GIF")

        with self.assertRaises(ServiceError) as caught:
            documents.validate_document(UploadFile(buffer.getvalue()))

        self.assertEqual(caught.exception.status_code, 415)
        self.assertEqual(caught.exception.code, ErrorCode.DOCUMENT_FORMAT_UNSUPPORTED)

    def test_the_stored_bytes_carry_no_exif(self) -> None:
        with_metadata = image_bytes(exif=True)
        self.assertIn(b"Exif", with_metadata)

        result = documents.validate_document(UploadFile(with_metadata))

        # Re-encoded, so the metadata is gone. An identity photograph that
        # carries coordinates is worse than the one that was asked for.
        self.assertNotIn(b"Exif", result.data)
        self.assertNotIn(b"SecretCameraMaker", result.data)

    def test_a_png_carrying_exif_loses_it(self) -> None:
        buffer = io.BytesIO()
        exif_block = Image.Exif()
        exif_block[0x010F] = "SecretCameraMaker"
        Image.new("RGB", (640, 480), (200, 180, 160)).save(
            buffer, format="PNG", exif=exif_block.tobytes()
        )
        with_metadata = buffer.getvalue()
        self.assertIn(b"eXIf", with_metadata)

        result = documents.validate_document(UploadFile(with_metadata))

        self.assertNotIn(b"eXIf", result.data)
        self.assertNotIn(b"SecretCameraMaker", result.data)

    def test_an_image_above_the_pixel_ceiling_is_refused_before_decoding(self) -> None:
        # No IDAT, so a decoder that ran first would fail on the missing data.
        # The message proves the size check answered instead.
        with self.assertRaises(ServiceError) as caught:
            documents.validate_document(UploadFile(forged_png(20000, 10000)))

        self.assertEqual(caught.exception.status_code, 415)
        self.assertEqual(caught.exception.code, ErrorCode.DOCUMENT_UNPROCESSABLE)
        self.assertIn("too large", caught.exception.message)

    def test_a_decompression_bomb_is_refused_rather_than_decoded(self) -> None:
        # 400 megapixels: past twice Pillow's own ceiling, so `open` raises.
        with self.assertRaises(ServiceError) as caught:
            documents.validate_document(UploadFile(forged_png(20000, 20000)))

        self.assertEqual(caught.exception.status_code, 415)
        self.assertEqual(caught.exception.code, ErrorCode.DOCUMENT_UNPROCESSABLE)
        self.assertIn("too large", caught.exception.message)

    def test_the_sanitized_image_is_still_readable(self) -> None:
        result = documents.validate_document(UploadFile(image_bytes(exif=True)))

        reopened = Image.open(io.BytesIO(result.data))

        self.assertEqual(reopened.size, (640, 480))


class ObjectKeyTests(TestCase):
    def test_the_key_is_built_from_ids_not_the_filename(self) -> None:
        user_id = uuid.uuid4()
        submission_id = uuid.uuid4()

        key = documents.object_key(user_id, submission_id, "jpg")

        self.assertEqual(key, f"ktp/{user_id}/{submission_id}.jpg")

    def test_a_hostile_filename_cannot_reach_the_key(self) -> None:
        # `object_key` takes no filename at all, which is the point: there is no
        # argument through which `../../etc/passwd` could arrive.
        key = documents.object_key(uuid.uuid4(), uuid.uuid4(), "png")

        self.assertNotIn("..", key)
        self.assertTrue(key.startswith("ktp/"))


@override_settings(**STORAGE_OVERRIDES)
class StorageTests(TestCase):
    def test_an_object_is_written_and_read_back(self) -> None:
        with private_bucket():
            document = documents.validate_document(UploadFile(image_bytes()))
            key = documents.object_key(uuid.uuid4(), uuid.uuid4(), "jpg")

            documents.store_document(key, document)

            storage = documents.ktp_storage()
            self.assertTrue(storage.exists(key))
            self.assertEqual(storage.size(key), document.byte_size)

    def test_the_object_is_stored_with_its_image_type(self) -> None:
        # Not the default `binary/octet-stream`: the type is what lets a signed
        # URL open as an image in the reviewer's browser instead of downloading.
        with private_bucket():
            document = documents.validate_document(UploadFile(image_bytes()))
            key = documents.object_key(uuid.uuid4(), uuid.uuid4(), "jpg")
            documents.store_document(key, document)

            meta = documents.ktp_storage().bucket.Object(key).content_type

            self.assertEqual(meta, "image/jpeg")

    def test_the_object_is_not_publicly_readable(self) -> None:
        with private_bucket():
            document = documents.validate_document(UploadFile(image_bytes()))
            key = documents.object_key(uuid.uuid4(), uuid.uuid4(), "jpg")
            documents.store_document(key, document)

            storage = documents.ktp_storage()
            # No ACL was set, so the object inherits the bucket's private policy
            # and its plain URL is not a way in.
            self.assertIsNone(storage.get_object_parameters(key).get("ACL"))

    def test_a_presigned_url_carries_a_signature_and_an_expiry(self) -> None:
        with private_bucket():
            document = documents.validate_document(UploadFile(image_bytes()))
            key = documents.object_key(uuid.uuid4(), uuid.uuid4(), "jpg")
            documents.store_document(key, document)

            url, expires_at = documents.presigned_url(key)

            self.assertIn("X-Amz-Signature", url)
            self.assertIn("X-Amz-Expires", url)
            self.assertIsNotNone(expires_at)

    @override_settings(AWS_S3_PUBLIC_ENDPOINT_URL="http://192.168.2.109:9000")
    def test_the_signed_url_uses_the_public_endpoint(self) -> None:
        with private_bucket():
            document = documents.validate_document(UploadFile(image_bytes()))
            key = documents.object_key(uuid.uuid4(), uuid.uuid4(), "jpg")
            documents.store_document(key, document)

            url, _ = documents.presigned_url(key)

            self.assertTrue(url.startswith("http://192.168.2.109:9000/"))
            self.assertIn("X-Amz-Signature", url)

    @override_settings(PRESIGNED_URL_TTL_SECONDS=120)
    def test_the_expiry_comes_from_settings(self) -> None:
        with private_bucket():
            document = documents.validate_document(UploadFile(image_bytes()))
            key = documents.object_key(uuid.uuid4(), uuid.uuid4(), "jpg")
            documents.store_document(key, document)

            url, _ = documents.presigned_url(key)

            self.assertIn("X-Amz-Expires=120", url)

    def test_a_delete_removes_the_object(self) -> None:
        with private_bucket():
            document = documents.validate_document(UploadFile(image_bytes()))
            key = documents.object_key(uuid.uuid4(), uuid.uuid4(), "jpg")
            documents.store_document(key, document)

            documents.delete_document(key)

            self.assertFalse(documents.ktp_storage().exists(key))

    def test_deleting_an_absent_object_is_not_an_error(self) -> None:
        with private_bucket():
            documents.delete_document("ktp/nothing/here.jpg")


@override_settings(**STORAGE_OVERRIDES)
class OrphanTests(TestCase):
    def setUp(self) -> None:
        from apps.users.tests.test_verification import make_user

        self.user = make_user()

    def store(self) -> str:
        document = documents.validate_document(UploadFile(image_bytes()))
        key = documents.object_key(self.user.id, uuid.uuid4(), "jpg")
        documents.store_document(key, document)
        return key

    def past_the_orphan_bound(self):
        """A clock far enough ahead that a just-written object counts as old."""
        from django.conf import settings

        return timezone.now() + timedelta(
            hours=settings.ORPHAN_OBJECT_MAX_AGE_HOURS + 1
        )

    def test_an_object_with_no_row_is_an_orphan(self) -> None:
        with private_bucket():
            key = self.store()

            self.assertEqual(
                documents.orphan_objects(now=self.past_the_orphan_bound()), [key]
            )

    def test_an_object_with_a_row_is_not_an_orphan(self) -> None:
        with private_bucket():
            key = self.store()
            VerificationSubmission.objects.create(
                user=self.user,
                legal_name="Rani Puspita",
                id_number="3201234567890123",
                object_key=key,
            )

            self.assertEqual(
                documents.orphan_objects(now=self.past_the_orphan_bound()), []
            )

    def test_a_young_orphan_is_left_alone(self) -> None:
        # The row may still be committing. Deleting inside that window would
        # destroy a document for a submission that then exists without one.
        with private_bucket():
            self.store()

            self.assertEqual(documents.orphan_objects(now=timezone.now()), [])

    def test_purging_deletes_every_orphan(self) -> None:
        with private_bucket():
            key = self.store()

            removed = documents.purge_orphans(now=self.past_the_orphan_bound())

            self.assertEqual(removed, [key])
            self.assertFalse(documents.ktp_storage().exists(key))

    def test_a_submission_without_an_object_is_not_an_orphan(self) -> None:
        # A submission made before storage existed has an empty key, and an empty
        # key must not be treated as a reference to some object.
        with private_bucket():
            VerificationSubmission.objects.create(
                user=self.user,
                legal_name="Rani Puspita",
                id_number="3201234567890123",
                object_key="",
            )

            self.assertEqual(documents.orphan_objects(), [])
