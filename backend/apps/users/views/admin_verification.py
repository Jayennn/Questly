"""The review side of verification: queue, claim, detail, and the two decisions."""

import uuid
from typing import Any, cast

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.request import Request
from rest_framework.response import Response

from apps.audit import services as audit
from apps.audit.models import AuditAction
from apps.users import selectors, services
from apps.users.permissions import IsAdmin
from apps.users.serializers import (
    VerificationDecisionSerializer,
    VerificationRejectSerializer,
    queue_payload,
    reviewer_payload,
)
from apps.users.services import documents
from config.errors import ErrorCode, ServiceError
from config.responses import (
    errorResponse,
    serviceErrorResponse,
    successResponse,
)


@api_view(["GET"])
@permission_classes([IsAdmin])
def verification_queue(request: Request) -> Response:
    """The review queue, oldest first.

    Admin-only. The rows carry the identity number, which is why this is the one
    listing in the project that returns it — and why it is not reachable by an
    ordinary account.
    """
    try:
        page = selectors.pending_for_review(
            cast(dict[str, Any], request.query_params), request.user
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Verification queue retrieved successfully",
        data={
            "count": page["count"],
            "page": page["page"],
            "page_size": page["page_size"],
            "total_pages": (page["count"] + page["page_size"] - 1) // page["page_size"],
            # `queue_payload`, not `reviewer_payload`: a listing that carried the
            # national ID could be scraped in one request, which is the separation
            # the contract's E-07/E-08 pair exists for.
            "results": [queue_payload(row) for row in page["results"]],
        },
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def claim_verification(request: Request, submission_id: uuid.UUID) -> Response:
    """E-63: take the exclusive, expiring right to judge one submission.

    Claiming is not deciding: it changes no `verification_status`. What it buys is
    the authorization to read the document through E-08, so two Admins cannot
    judge the same identity in parallel and a queue listing cannot be scraped for
    documents.
    """
    try:
        row = services.claim(request.user, submission_id)
        submission = selectors.read_submission(submission_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    # Raw columns: pyright's django-stubs does not model `<fk>_id`.
    claim_submission_id = row.submission_id  # type: ignore[attr-defined]
    claim_admin_id = row.admin_id  # type: ignore[attr-defined]
    return successResponse(
        message="Submission claimed for review",
        data={
            "claim": {
                "id": str(row.id),
                "verification_id": str(claim_submission_id),
                "admin_id": str(claim_admin_id),
                "claimed_at": row.claimed_at.isoformat(),
                "expires_at": row.expires_at.isoformat(),
            },
            "submission": {
                "id": str(submission.id),
                "status": submission.status,
                "document_state": submission.document_state,
            },
        },
    )


@api_view(["GET"])
@permission_classes([IsAdmin])
def verification_detail(request: Request, submission_id: uuid.UUID) -> Response:
    """E-08: one submission, for the Admin holding the claim.

    The identity number and a short-lived signed URL for the document. A
    submission made before storage existed has no key, and the response says so in
    `document_url_note` rather than returning a placeholder a client might render
    as an image.

    Refused for an Admin who does not hold the claim: the claim is the
    authorization, so an unclaimed read is an unauthorized one.
    """
    try:
        submission = selectors.read_submission(submission_id, reviewer=request.user)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    data = reviewer_payload(submission)

    if submission.object_key:
        url, expires_at = documents.presigned_url(submission.object_key)
        data["document_url"] = url
        data["document_url_expires_at"] = expires_at
        data["document_url_note"] = None
        # Every issuance is audited, and only the fact of it: the URL is a bearer
        # token for one identity document and must not be written anywhere.
        audit.record(
            action=AuditAction.KTP_DOCUMENT_VIEWED,
            object_type="user_verification",
            object_id=submission.id,
            actor=request.user,
            metadata={"object_key": submission.object_key},
        )
    else:
        # A submission made before storage existed. Saying so is better than
        # returning a URL that cannot be produced.
        data["document_url"] = None
        data["document_url_expires_at"] = None
        data["document_url_note"] = (
            "This submission was made before identity documents were stored, so "
            "there is no image to review."
        )

    data["retention"] = services.retention_policy()

    return successResponse(
        message="Submission retrieved for review",
        data=data,
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def approve_verification(request: Request, submission_id: uuid.UUID) -> Response:
    """Mark a submission verified, and the account with it."""
    serializer = VerificationDecisionSerializer(data=cast(dict[str, Any], request.data))
    if not serializer.is_valid():
        return errorResponse(
            code=ErrorCode.VALIDATION_ERROR,
            message="An approval has to record whether the name matched",
            details=cast(Any, serializer.errors),
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    cleaned = cast(dict[str, Any], serializer.validated_data)
    try:
        submission = services.approve(
            request.user,
            submission_id,
            name_matches_document=bool(cleaned["name_matches_document"]),
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Verification approved",
        data=reviewer_payload(submission),
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def reject_verification(request: Request, submission_id: uuid.UUID) -> Response:
    """Refuse a submission, recording why."""
    serializer = VerificationRejectSerializer(data=cast(dict[str, Any], request.data))
    if not serializer.is_valid():
        return errorResponse(
            code=ErrorCode.VERIFICATION_REJECTION_REASON_REQUIRED,
            message="A rejection needs a reason",
            details=cast(Any, serializer.errors),
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    cleaned = cast(dict[str, Any], serializer.validated_data)

    name_matches = cast(dict[str, Any], request.data).get("name_matches_document")

    try:
        submission = services.reject(
            request.user,
            submission_id,
            str(cleaned["reason"]),
            # Left as None when the reviewer did not say: a rejection for a
            # blurred photograph means nobody compared the names, and the flag
            # must not claim they did.
            name_matches_document=(
                bool(name_matches) if isinstance(name_matches, bool) else None
            ),
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Verification rejected",
        data=reviewer_payload(submission),
    )
