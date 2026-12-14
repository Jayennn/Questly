"""Profile photos: validate, store privately, serve by signature.

The procedure is the identity document's, for the same reasons:

1. Validate the bytes — format, size and dimensions **from the decoded image**,
   never from the declared content type.
2. Write the object under a server-generated key.
3. Persist the key on the row, and delete the previous object only after the
   commit succeeds, so a failed write leaves the old photo intact.

The differences from a KTP are the limits and the key: an avatar is small, and
its key carries a fresh id per upload so a client that cached the previous
signed URL cannot be served a stale image from a cache keyed on the path.
"""

import contextlib
import io
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from PIL import Image, UnidentifiedImageError

from apps.users.models import User
from config.errors import ErrorCode, ServiceError
from config.storage import avatar_storage

# What Pillow reports, mapped to the extension used in the key.
ALLOWED_FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}

# A decompression bomb is a small file that decodes to gigabytes. An avatar needs
# a fraction of a phone photo's pixels; the ceiling is a 415 rather than a swap.
MAX_DECODED_PIXELS = 20_000_000


@dataclass(frozen=True)
class ValidatedAvatar:
    """The sanitized bytes, and what the row and the client need to know."""

    data: bytes
    content_type: str
    extension: str
    width: int
    height: int
    byte_size: int


def validate_avatar(raw: Any) -> ValidatedAvatar:
    """Decode an upload, refuse it if it is not an acceptable image, strip EXIF.

    Re-encoded rather than stored as sent: an avatar uploaded from a phone
    carries the coordinates of where it was taken, and a profile photo is the one
    image a stranger is meant to see.
    """
    if raw is None:
        raise ServiceError(
            "Avatar is invalid",
            400,
            {"file": ["is required"]},
            code=ErrorCode.VALIDATION_ERROR,
        )

    data = raw.read() if hasattr(raw, "read") else bytes(raw)
    if not data:
        raise ServiceError(
            "Avatar is invalid",
            400,
            {"file": ["is empty"]},
            code=ErrorCode.VALIDATION_ERROR,
        )

    if len(data) > settings.AVATAR_MAX_BYTES:
        raise ServiceError(
            f"The file must be at most {settings.AVATAR_MAX_BYTES} bytes",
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

    if width < settings.AVATAR_MIN_WIDTH or height < settings.AVATAR_MIN_HEIGHT:
        raise ServiceError(
            f"The photo must be at least {settings.AVATAR_MIN_WIDTH}x"
            f"{settings.AVATAR_MIN_HEIGHT}",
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

    return ValidatedAvatar(
        data=sanitized,
        content_type=f"image/{'jpeg' if fmt == 'JPEG' else fmt.lower()}",
        extension=ALLOWED_FORMATS[fmt],
        width=width,
        height=height,
        byte_size=len(sanitized),
    )


def _strip_metadata(image: Image.Image, fmt: str) -> bytes:
    """Re-encode from the pixel data, which is what drops EXIF and text chunks."""
    buffer = io.BytesIO()

    if fmt == "JPEG":
        image.convert("RGB").save(buffer, format="JPEG", quality=90, optimize=True)
    elif fmt == "PNG":
        image.save(buffer, format="PNG", optimize=True)
    else:
        image.convert("RGB").save(buffer, format="WEBP", quality=90)

    return buffer.getvalue()


def object_key(user_id: uuid.UUID, extension: str) -> str:
    """The key for one upload.

    Server-generated, and unique per upload rather than per user: the previous
    object is deleted on success, and a new path means no cache can serve the old
    photo after it was replaced.
    """
    return f"avatar/{user_id}/{uuid.uuid4()}.{extension}"


def store_avatar(key: str, avatar: ValidatedAvatar) -> None:
    """Write the object to the private bucket, before any row points at it."""
    body = io.BytesIO(avatar.data)
    body.content_type = avatar.content_type  # type: ignore[attr-defined]
    try:
        avatar_storage().save(key, body)
    except Exception as exc:
        # 503: storage being unreachable is a dependency failure, not a bad
        # request, and the client should retry rather than change the file.
        raise ServiceError(
            "Object storage is unavailable", 503, code=ErrorCode.STORAGE_UNAVAILABLE
        ) from exc


def _delete(key: str) -> None:
    with contextlib.suppress(Exception):
        avatar_storage().delete(key)


def presigned_url(key: str) -> tuple[str, str]:
    """A short-lived read URL, and when it stops working.

    Signed for `AWS_S3_PUBLIC_ENDPOINT_URL`: the signature covers the host, so a
    URL minted for the loopback the API writes through does not render on a
    phone.
    """
    url = avatar_storage(endpoint_url=settings.AWS_S3_PUBLIC_ENDPOINT_URL or None).url(
        key
    )
    expires_at = timezone.now() + timedelta(seconds=settings.PRESIGNED_URL_TTL_SECONDS)
    return url, expires_at.isoformat()


def photo_url(key: str) -> str | None:
    """The signed URL for a stored avatar, or None when there is none."""
    return presigned_url(key)[0] if key else None


def orphan_objects(now: Any = None) -> list[str]:
    """Keys under `avatar/` with no row, older than the orphan bound.

    The same residue the identity and evidence sweeps handle: an object written
    before the row that points at it, where the process died in between. An
    avatar with no row is a photo of a person that nothing explains and nobody
    can withdraw — the upload replaced or removed it as far as the account is
    concerned — so it must not stay in the bucket.
    """
    moment = now or timezone.now()
    cutoff = moment - timedelta(hours=settings.ORPHAN_OBJECT_MAX_AGE_HOURS)

    storage = avatar_storage()
    # `avatar_key=""` is the "no photo" state, not a reference to an object, so
    # it is excluded and the set keeps meaning "keys a row points at".
    referenced = set(
        User.objects.exclude(avatar_key="").values_list("avatar_key", flat=True)
    )

    orphans: list[str] = []
    for entry in storage.bucket.objects.filter(Prefix="avatar/"):
        key = entry.key
        if key in referenced:
            continue
        modified = entry.last_modified
        if modified is not None and modified > cutoff:
            # Too young to judge: the row may still be committing.
            continue
        orphans.append(key)

    return orphans


def purge_orphans(now: Any = None) -> list[str]:
    """Delete every orphan in the avatar bucket, returning the keys removed."""
    removed: list[str] = []
    for key in orphan_objects(now):
        _delete(key)
        removed.append(key)
    return removed


def set_avatar(user: User, raw: Any) -> User:
    """Validate, store and attach a new avatar, removing the previous one."""
    avatar = validate_avatar(raw)
    key = object_key(user.id, avatar.extension)
    store_avatar(key, avatar)

    previous = user.avatar_key
    user.avatar_key = key
    user.save(update_fields=["avatar_key", "updated_at"])

    if previous:
        # After the commit, so a rolled-back row change cannot leave the only
        # copy of the old photo deleted.
        transaction.on_commit(lambda: _delete(previous))

    return user


def clear_avatar(user: User) -> User:
    """Detach the avatar and delete the object after the commit."""
    previous = user.avatar_key
    if not previous:
        return user

    user.avatar_key = ""
    user.save(update_fields=["avatar_key", "updated_at"])
    transaction.on_commit(lambda: _delete(previous))
    return user
