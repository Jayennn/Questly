"""Identity documents: validate, store privately, serve by signature.

The upload procedure is the contract's §3.11, and the order matters:

1. Validate the bytes — type, size and dimensions **from the decoded image**, not
   from the declared header. A client can claim `image/png` for anything.
2. Write the object under a server-generated key.
3. Commit the row that references it.

If step 3 fails after step 2, the object is an orphan and the sweep deletes it
within `ORPHAN_OBJECT_MAX_AGE_HOURS`. If step 2 fails, no row exists and the
client retries. There is no state in which a row points at nothing.

Two rules specific to identity documents:

- **EXIF is stripped by re-encoding.** A photograph of a KTP can carry GPS
  coordinates in its metadata, and an identity document that tells you where the
  person lives is worse than the one you asked for.
- **Nothing is moderated.** A KTP is never sent to a moderation provider
  (contract §3.13), so there is no `pending` state here and no retry job.
"""

import contextlib
import io
import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.utils import timezone
from PIL import Image, UnidentifiedImageError

from config.errors import ErrorCode, ServiceError
from config.storage import ktp_storage

ALLOWED_FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}

MAX_DECODED_PIXELS = 40_000_000


@dataclass(frozen=True)
class ValidatedDocument:
    """The sanitized bytes, and the facts a reviewer or an audit row needs."""

    data: bytes
    content_type: str
    extension: str
    width: int
    height: int
    byte_size: int


def validate_document(raw: Any) -> ValidatedDocument:
    """Decode an upload, refuse it if it is not an acceptable image, strip EXIF.

    Returns re-encoded bytes rather than the original: that is the only way to
    remove metadata, and an identity photograph's metadata is exactly what must
    not be stored.
    """
    if raw is None:
        raise ServiceError(
            "Verification submission invalid",
            400,
            {"file": ["is required"]},
            code=ErrorCode.VERIFICATION_SUBMISSION_INVALID,
        )

    data = raw.read() if hasattr(raw, "read") else bytes(raw)
    if not data:
        raise ServiceError(
            "Verification submission invalid",
            400,
            {"file": ["is empty"]},
            code=ErrorCode.VERIFICATION_SUBMISSION_INVALID,
        )

    if len(data) > settings.KTP_MAX_BYTES:
        raise ServiceError(
            f"The file must be at most {settings.KTP_MAX_BYTES} bytes",
            413,
            code=ErrorCode.DOCUMENT_TOO_LARGE,
        )

    try:
        image = Image.open(io.BytesIO(data))
    except Image.DecompressionBombError as exc:
        raise ServiceError(
            "The image is too large to process",
            415,
            code=ErrorCode.DOCUMENT_UNPROCESSABLE,
        ) from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise ServiceError(
            "The file is not a readable image",
            415,
            code=ErrorCode.DOCUMENT_UNREADABLE,
        ) from exc

    fmt = (image.format or "").upper()
    if fmt not in ALLOWED_FORMATS:
        raise ServiceError(
            "Only JPEG, PNG and WebP are accepted",
            415,
            code=ErrorCode.DOCUMENT_FORMAT_UNSUPPORTED,
        )

    width, height = image.size
    if width * height > MAX_DECODED_PIXELS:
        raise ServiceError(
            "The image is too large to process",
            415,
            code=ErrorCode.DOCUMENT_UNPROCESSABLE,
        )

    if width < settings.KTP_MIN_WIDTH or height < settings.KTP_MIN_HEIGHT:
        raise ServiceError(
            "The image is too small: "
            f"at least {settings.KTP_MIN_WIDTH}x{settings.KTP_MIN_HEIGHT} "
            "is required so the identity number stays readable",
            415,
            code=ErrorCode.DOCUMENT_TOO_SMALL,
        )

    try:
        image.load()
    except OSError as exc:
        raise ServiceError(
            "The file is not a readable image",
            415,
            code=ErrorCode.DOCUMENT_UNREADABLE,
        ) from exc

    sanitized = _strip_metadata(image, fmt)

    return ValidatedDocument(
        data=sanitized,
        content_type=f"image/{'jpeg' if fmt == 'JPEG' else fmt.lower()}",
        extension=ALLOWED_FORMATS[fmt],
        width=width,
        height=height,
        byte_size=len(sanitized),
    )


def _strip_metadata(image: Image.Image, fmt: str) -> bytes:
    """Re-encode without EXIF, ICC or text chunks.

    Pillow writes only what it is given, so constructing a fresh image from the
    pixel data is what drops the metadata — passing `exif=b""` is not enough,
    because other chunks survive.
    """
    buffer = io.BytesIO()

    if fmt == "JPEG":
        image.convert("RGB").save(buffer, format="JPEG", quality=92, optimize=True)
    elif fmt == "PNG":
        image.save(buffer, format="PNG", optimize=True)
    else:
        image.convert("RGB").save(buffer, format="WEBP", quality=92)

    return buffer.getvalue()


logger = logging.getLogger(__name__)


def object_key(user_id: uuid.UUID, submission_id: uuid.UUID, extension: str) -> str:
    """The key for one submission's document.

    Server-generated from ids, never from the uploaded filename: a
    client-supplied name is a path traversal and a collision. The user and
    submission ids are both UUIDs, so the key cannot be guessed from a username.
    """
    return f"ktp/{user_id}/{submission_id}.{extension}"


def store_document(key: str, document: ValidatedDocument) -> None:
    """Write the object to the private bucket.

    A failure here raises before any row exists, which is the contract's "no
    partial state": the client retries and nothing is left behind.
    """
    body = io.BytesIO(document.data)
    body.content_type = document.content_type  # type: ignore[attr-defined]
    try:
        ktp_storage().save(key, body)
    except Exception as exc:
        logger.exception("Failed to store KTP document %s", key)
        raise ServiceError(
            "Object storage is unavailable", 503, code=ErrorCode.STORAGE_UNAVAILABLE
        ) from exc


def delete_document(key: str) -> None:
    """Remove an object, tolerating its absence.

    Used by the compensating path and the orphan sweep. A delete that fails
    because the object is already gone is the outcome it wanted.
    """
    with contextlib.suppress(Exception):
        ktp_storage().delete(key)


def presigned_url(key: str) -> tuple[str, str]:
    """A short-lived read URL, and when it stops working.

    The TTL is `PRESIGNED_URL_TTL_SECONDS` (600). It is returned rather than
    logged, cached or embedded in a notification: a signed URL is a bearer token
    for one identity document.
    """
    storage = ktp_storage(endpoint_url=settings.AWS_S3_PUBLIC_ENDPOINT_URL or None)
    url = storage.url(key)
    expires_at = timezone.now() + timedelta(seconds=settings.PRESIGNED_URL_TTL_SECONDS)
    return url, expires_at.isoformat()


def orphan_objects(now: Any = None) -> list[str]:
    """Keys under `ktp/` with no submission row, older than the orphan bound.

    An orphan is the residue of an upload whose row never committed. It is not a
    submission: nothing references it, nobody decided it, and it must not be
    kept — it is an identity document with no record explaining why it exists.
    """
    from apps.users.models import VerificationSubmission

    moment = now or timezone.now()
    cutoff = moment - timedelta(hours=settings.ORPHAN_OBJECT_MAX_AGE_HOURS)

    storage = ktp_storage()
    referenced = set(
        VerificationSubmission.objects.exclude(object_key="").values_list(
            "object_key", flat=True
        )
    )

    orphans: list[str] = []
    for entry in storage.bucket.objects.filter(Prefix="ktp/"):
        key = entry.key
        if key in referenced:
            continue
        modified = entry.last_modified
        if modified is not None and modified > cutoff:
            continue
        orphans.append(key)

    return orphans


def purge_orphans(now: Any = None) -> list[str]:
    """Delete every orphan, returning the keys removed."""
    removed: list[str] = []
    for key in orphan_objects(now):
        delete_document(key)
        removed.append(key)
    return removed
