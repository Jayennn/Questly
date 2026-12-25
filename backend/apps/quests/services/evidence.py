"""Completion evidence: the photos that back "the work is done" (E-34).

The rule this module exists to hold is the one `complete_work` used to break: a
quest reaches `completed` because the Adventurer showed the work, not because they
said so. `complete_work` refuses a quest with no evidence on it, and this is the
only way to put evidence there.

## The upload procedure

Same three steps as an identity document, for the same reason:

1. Validate the bytes — format, size and dimensions **from the decoded image**,
   never from the declared header. A client can claim `image/jpeg` for anything.
2. Assess it, and record the verdict on the row.
3. Write the object under a server-generated key, then commit the row.

Step 3 is ordered that way round (object, then row) because the compensating
delete is cheap and a row pointing at nothing is not: if the insert fails the
object is removed here. `orphan_objects`/`purge_orphans` cover the case this path
cannot: the process dying between the write and the row's commit.

## Who may see it

The Quest Giver and the assigned Adventurer — the two people the work is between —
plus an Admin. Nobody else, and the check is on the quest's participation, not on
who has the id: an unrelated account that guesses a quest id gets `403`.

## Moderation

There is no third-party scanner in this build and no key that would make one work
offline, so the seam is honest about it: `apps.quests.services.moderation` defines
the interface, `LocalModerator` implements it with deterministic checks, and
`EVIDENCE_MODERATOR` names which one runs. An upload that the moderator flags is
still stored and still readable by the participants — it is a photo a person will
judge — but an Admin can remove it, and a removed item stops being served.
"""

import contextlib
import io
import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, cast

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from PIL import Image, UnidentifiedImageError

from apps.audit import services as audit
from apps.audit.models import AuditAction
from apps.notifications.enums import NotificationType
from apps.notifications.services import notify
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.quests.models.evidence import EvidenceModeration, QuestEvidence
from apps.quests.services.moderation import get_moderator
from apps.users.enums import Role
from apps.users.models import User
from config.errors import ErrorCode, ServiceError
from config.storage import evidence_storage

logger = logging.getLogger(__name__)

ALLOWED_FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
MAX_DECODED_PIXELS = 40_000_000


@dataclass(frozen=True)
class ValidatedEvidence:
    """The sanitized bytes, and the facts the row and the moderator need."""

    data: bytes
    content_type: str
    extension: str
    width: int
    height: int


def _decode(raw: Any) -> ValidatedEvidence:
    return decode_photo(
        raw,
        max_bytes=settings.EVIDENCE_MAX_BYTES,
        min_width=settings.EVIDENCE_MIN_WIDTH,
        min_height=settings.EVIDENCE_MIN_HEIGHT,
    )


def decode_photo(
    raw: Any, *, max_bytes: int, min_width: int = 1, min_height: int = 1
) -> ValidatedEvidence:
    """Decode an upload, refusing anything that is not an acceptable image.

    The refusals reuse the transport codes the identity path already uses —
    "too large", "unreadable", "unsupported format" are the same conditions here,
    and a second name for each would split a client's branch in two. Only the
    sentences differ, because what to do about a rejected proof photo is not what
    to do about a rejected KTP.
    """
    if raw is None:
        raise ServiceError(
            "Evidence upload invalid",
            400,
            {"file": ["is required"]},
            code=ErrorCode.EVIDENCE_INVALID,
        )

    data = raw.read() if hasattr(raw, "read") else bytes(raw)
    if not data:
        raise ServiceError(
            "Evidence upload invalid",
            400,
            {"file": ["is empty"]},
            code=ErrorCode.EVIDENCE_INVALID,
        )

    if len(data) > max_bytes:
        raise ServiceError(
            f"The photo must be at most {max_bytes} bytes",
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
        # 415, not 400: the bytes are not an image, whatever the filename said.
        raise ServiceError(
            "The file is not a readable image",
            415,
            code=ErrorCode.DOCUMENT_UNREADABLE,
        ) from exc

    fmt = (image.format or "").upper()
    if fmt not in ALLOWED_FORMATS:
        raise ServiceError(
            "Only JPEG, PNG and WebP photos are accepted",
            415,
            code=ErrorCode.DOCUMENT_FORMAT_UNSUPPORTED,
        )

    width, height = image.size
    # Decided from the header, before the decode: a small file can declare
    # dimensions that decode to gigabytes.
    if width * height > MAX_DECODED_PIXELS:
        raise ServiceError(
            "The image is too large to process",
            415,
            code=ErrorCode.DOCUMENT_UNPROCESSABLE,
        )

    if width < min_width or height < min_height:
        raise ServiceError(
            f"The photo must be at least {min_width}x"
            f"{min_height} so the work is visible",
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

    return ValidatedEvidence(
        # Re-encoded, which is what drops EXIF: a proof photo of a doorstep must
        # not carry the GPS coordinates of the doorstep.
        data=_strip_metadata(image, fmt),
        content_type=f"image/{'jpeg' if fmt == 'JPEG' else fmt.lower()}",
        extension=ALLOWED_FORMATS[fmt],
        width=width,
        height=height,
    )


def _strip_metadata(image: Image.Image, fmt: str) -> bytes:
    """Re-encode without EXIF, ICC or text chunks."""
    buffer = io.BytesIO()
    if fmt == "JPEG":
        image.convert("RGB").save(buffer, format="JPEG", quality=88, optimize=True)
    elif fmt == "PNG":
        image.save(buffer, format="PNG", optimize=True)
    else:
        image.convert("RGB").save(buffer, format="WEBP", quality=88)
    return buffer.getvalue()


def object_key(quest_id: uuid.UUID, evidence_id: uuid.UUID, extension: str) -> str:
    """The key for one item of evidence.

    Server-generated from ids, never from the uploaded filename: a client-supplied
    name is a path traversal and a collision. The `evidence/` prefix is what makes
    the bucket self-describing, and it is the prefix an orphan sweep would scan.
    """
    return f"evidence/{quest_id}/{evidence_id}.{extension}"


def _store(key: str, evidence: ValidatedEvidence) -> None:
    body = io.BytesIO(evidence.data)
    body.content_type = evidence.content_type  # type: ignore[attr-defined]
    try:
        evidence_storage().save(key, body)
    except Exception as exc:
        # 503 rather than 500: storage being unreachable is a dependency failure,
        # and the client should retry rather than conclude the request was wrong.
        raise ServiceError(
            "Object storage is unavailable", 503, code=ErrorCode.STORAGE_UNAVAILABLE
        ) from exc


def _delete(key: str) -> None:
    with contextlib.suppress(Exception):
        evidence_storage().delete(key)


def presigned_url(key: str) -> tuple[str, str]:
    """A short-lived read URL, and when it stops working.

    Signed against `AWS_S3_PUBLIC_ENDPOINT_URL` rather than the endpoint uploads
    use. The signature covers the host, so a URL minted for `127.0.0.1` is
    useless to a phone that reaches storage through `adb reverse` or the LAN
    address — and rewriting the host afterwards would invalidate the signature.
    The two are the same value unless a deployment says otherwise.
    """
    url = evidence_storage(
        endpoint_url=settings.AWS_S3_PUBLIC_ENDPOINT_URL or None
    ).url(key)
    expires_at = timezone.now() + timedelta(seconds=settings.PRESIGNED_URL_TTL_SECONDS)
    return url, expires_at.isoformat()


def _locked_quest(quest_id: uuid.UUID) -> Quest:
    quest = Quest.objects.select_for_update().filter(id=quest_id).first()
    if quest is None:
        raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)
    return quest


def _assignment(quest: Quest, adventurer: User) -> QuestApplication | None:
    return QuestApplication.objects.filter(
        quest=quest,
        adventurer=adventurer,
        status=ApplicationStatus.ACCEPTED,
    ).first()


def is_participant(quest: Quest, viewer: User) -> bool:
    """Whether `viewer` is one of the two people the work is between, or an Admin."""
    # The fk id, not `quest.quest_giver.id`: the latter is a query for a value
    # already on the row. `cast` because django-stubs does not declare `<fk>_id`.
    if viewer.role == Role.ADMIN or cast(Any, quest).quest_giver_id == viewer.id:
        return True
    return _assignment(quest, viewer) is not None


def add_evidence(adventurer: User, quest_id: uuid.UUID, raw_file: Any) -> QuestEvidence:
    """E-34: attach one photo to an in-progress quest.

    Only the assigned Adventurer, and only while the quest is `in_progress` — the
    state in which there is work to show. Before that there is nothing to prove;
    after it the proof is already the thing being confirmed, and adding to it
    would change what the Quest Giver is being asked to accept.
    """
    with transaction.atomic():
        quest = _locked_quest(quest_id)

        if _assignment(quest, adventurer) is None:
            raise ServiceError(
                "You are not the adventurer on this quest",
                403,
                code=ErrorCode.EVIDENCE_FORBIDDEN,
            )

        if quest.status != QuestStatus.IN_PROGRESS:
            raise ServiceError(
                "Evidence can only be added while the quest is in progress",
                409,
                code=ErrorCode.QUEST_NOT_IN_PROGRESS,
            )

        existing = QuestEvidence.objects.filter(
            quest=quest,
            moderation_status__in=[
                EvidenceModeration.APPROVED,
                EvidenceModeration.FLAGGED,
            ],
        ).count()
        if existing >= settings.EVIDENCE_MAX_ITEMS:
            raise ServiceError(
                f"A quest may carry at most {settings.EVIDENCE_MAX_ITEMS} photos",
                409,
                code=ErrorCode.EVIDENCE_LIMIT_REACHED,
            )

        validated = _decode(raw_file)
        verdict = get_moderator().assess(
            width=validated.width,
            height=validated.height,
            byte_size=len(validated.data),
        )

        evidence_id = uuid.uuid4()
        key = object_key(quest.id, evidence_id, validated.extension)

        # Outside the row's transaction boundary is not possible here — the quest
        # row is locked — but the upload is a network call, so it happens before
        # the insert and its failure leaves nothing behind.
        _store(key, validated)

        try:
            evidence = QuestEvidence.objects.create(
                id=evidence_id,
                quest=quest,
                uploaded_by=adventurer,
                object_key=key,
                content_type=validated.content_type,
                byte_size=len(validated.data),
                width=validated.width,
                height=validated.height,
                moderation_status=verdict.status,
                moderation_reason=verdict.reason,
            )
        except Exception:
            # The row did not commit, so the object is an orphan. Deleted here as
            # well as by any sweep: the sweep is the safety net, not the plan.
            _delete(key)
            raise

        audit.record(
            action=AuditAction.QUEST_EVIDENCE_ADDED,
            object_type="quest",
            object_id=quest.id,
            actor=adventurer,
            metadata={
                "evidence_id": str(evidence.id),
                "moderation_status": evidence.moderation_status,
                "byte_size": evidence.byte_size,
            },
        )

        # FR-037 / story 71, and the contract's matrix says "E-34 approved": a
        # flagged item is still visible to both participants in the evidence
        # list, but it is not announced as proof the work is done.
        if evidence.moderation_status == EvidenceModeration.APPROVED:
            notify(
                recipient=quest.quest_giver,
                type=NotificationType.EVIDENCE_UPLOADED,
                payload={
                    "quest_id": quest.id,
                    "evidence_id": evidence.id,
                },
            )

        return evidence


def list_evidence(
    viewer: User, quest_id: uuid.UUID
) -> list[tuple[QuestEvidence, str, str]]:
    """E-35: the quest's evidence, with a short-lived URL each.

    Returns `(row, url, expires_at)` so the caller does not have to know the TTL.
    Removed items are excluded: removal means the photo must not be served, and a
    listing that still linked it would be the one place it survived.
    """
    quest = Quest.objects.filter(id=quest_id).first()
    if quest is None:
        raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)

    if not is_participant(quest, viewer):
        raise ServiceError(
            "You are not a participant in this quest",
            403,
            code=ErrorCode.EVIDENCE_FORBIDDEN,
        )

    rows = QuestEvidence.objects.filter(quest=quest).exclude(
        moderation_status=EvidenceModeration.REMOVED
    )
    return [(row, *presigned_url(row.object_key)) for row in rows]


def remove_evidence(
    admin: User, quest_id: uuid.UUID, evidence_id: uuid.UUID, reason: str
) -> QuestEvidence:
    """An Admin removes an unsafe photo.

    The object is deleted as well as the row's status changed: a removed photo
    that is still in the bucket is still reachable by anything holding a URL, and
    the point of removal is that it stops being reachable. `object_key` is kept on
    the row as the record of what was removed.
    """
    reason = reason.strip()
    if len(reason) < 10:
        raise ServiceError(
            "Removal invalid",
            400,
            {"reason": ["must be at least 10 characters"]},
            code=ErrorCode.EVIDENCE_INVALID,
        )

    with transaction.atomic():
        evidence = (
            QuestEvidence.objects.select_for_update()
            .filter(id=evidence_id, quest_id=quest_id)
            .first()
        )
        if evidence is None:
            raise ServiceError(
                "Evidence not found", 404, code=ErrorCode.EVIDENCE_NOT_FOUND
            )
        if evidence.moderation_status == EvidenceModeration.REMOVED:
            return evidence

        _delete(evidence.object_key)

        evidence.moderation_status = EvidenceModeration.REMOVED
        evidence.moderation_reason = reason[:300]
        evidence.removed_at = timezone.now()
        evidence.removed_by = admin
        evidence.save(
            update_fields=[
                "moderation_status",
                "moderation_reason",
                "removed_at",
                "removed_by",
                "updated_at",
            ]
        )

        audit.record(
            action=AuditAction.QUEST_EVIDENCE_REMOVED,
            object_type="quest",
            object_id=evidence.quest_id,
            actor=admin,
            metadata={
                "evidence_id": str(evidence.id),
                "reason": evidence.moderation_reason,
            },
        )

        return evidence


def orphan_objects(now: Any = None) -> list[str]:
    """Keys under `evidence/` with no row, older than the orphan bound.

    The same residue the identity sweep handles: an object whose row never
    committed. It is not evidence of anything — nothing references it — and a
    photo of somebody's home with no record explaining why it exists must not be
    kept.
    """
    moment = now or timezone.now()
    cutoff = moment - timedelta(hours=settings.ORPHAN_OBJECT_MAX_AGE_HOURS)

    storage = evidence_storage()
    referenced = set(QuestEvidence.objects.values_list("object_key", flat=True))

    orphans: list[str] = []
    for entry in storage.bucket.objects.filter(Prefix="evidence/"):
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
    """Delete every orphan in the evidence bucket, returning the keys removed."""
    removed: list[str] = []
    for key in orphan_objects(now):
        _delete(key)
        removed.append(key)
    return removed


def has_evidence(quest: Quest) -> bool:
    """Whether the quest carries at least one photo that was not removed."""
    return (
        QuestEvidence.objects.filter(quest=quest)
        .exclude(moderation_status=EvidenceModeration.REMOVED)
        .exists()
    )
