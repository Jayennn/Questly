"""Quest evidence over HTTP: upload (E-34), read (E-35), and removal by an Admin.

The three handlers do nothing but parse, call one service, and shape the envelope.
Everything that decides — who may upload, which quest states accept it, what the
moderator said — lives in `apps.quests.services.evidence`.
"""

import uuid
from typing import Any, cast

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.quests.services import evidence as evidence_service
from apps.users.permissions import IsAdmin
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse
from config.throttling import throttled


def _payload(row: Any, url: str, expires_at: str) -> dict[str, Any]:
    """One item of evidence, as a client reads it.

    The signed URL is returned rather than a key: the bucket is private, and a key
    would be an invitation to construct a URL the platform does not authorize.
    """
    return {
        "id": str(row.id),
        "url": url,
        "url_expires_at": expires_at,
        "content_type": row.content_type,
        "width": row.width,
        "height": row.height,
        "byte_size": row.byte_size,
        "moderation_status": row.moderation_status,
        "moderation_reason": row.moderation_reason or None,
        "created_at": row.created_at.isoformat(),
    }


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
@throttled("evidence", methods=("POST",))
def evidence(request: Request, quest_id: uuid.UUID) -> Response:
    """List the quest's evidence, or attach one photo to it."""
    if request.method == "POST":
        return _upload(request, quest_id)

    try:
        rows = evidence_service.list_evidence(request.user, quest_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Evidence retrieved successfully",
        data={
            "count": len(rows),
            "results": [
                _payload(row, url, expires_at) for row, url, expires_at in rows
            ],
        },
    )


def _upload(request: Request, quest_id: uuid.UUID) -> Response:
    # DRF's default parsers already include `MultiPartParser`, and `request.data`
    # merges the uploaded part with the form fields — the same shape the identity
    # submission reads. Reaching into `request.FILES` instead would need a parser
    # declaration this view does not want (it would apply to the `GET` too).
    payload = cast(dict[str, Any], request.data)
    try:
        row = evidence_service.add_evidence(request.user, quest_id, payload.get("file"))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    # Signed once, here: the response is the client's first and only grant for
    # this object until it lists the evidence, and the listing issues its own.
    url, expires_at = evidence_service.presigned_url(row.object_key)
    return successResponse(
        message="Evidence uploaded",
        data={"evidence": _payload(row, url, expires_at)},
        status_code=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def remove(request: Request, quest_id: uuid.UUID, evidence_id: uuid.UUID) -> Response:
    """An Admin removes a photo that must not be served.

    The object is deleted, not merely hidden: a removal that leaves the bytes
    reachable is not a removal.
    """
    payload = cast(dict[str, Any], request.data)
    try:
        row = evidence_service.remove_evidence(
            request.user, quest_id, evidence_id, str(payload.get("reason") or "")
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Evidence removed",
        data={
            "evidence": {
                "id": str(row.id),
                "moderation_status": row.moderation_status,
                "moderation_reason": row.moderation_reason or None,
                "removed_at": row.removed_at.isoformat() if row.removed_at else None,
            }
        },
    )
