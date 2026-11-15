"""HTTP surface for accounts.

Each handler reads the request, calls one service function, and shapes the
response. No rule about whether an operation is allowed lives in this module.
"""

import uuid
from typing import Any, cast

from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    parser_classes,
    permission_classes,
)
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.audit import services as audit
from apps.audit.models import AuditAction
from apps.users import services
from apps.users.permissions import IsAdmin
from apps.users.serializers import (
    ProfileSerializer,
    PublicProfileSerializer,
    VerificationDecisionSerializer,
    VerificationRejectSerializer,
    queue_payload,
    reviewer_payload,
)
from apps.users.services import documents
from config.errors import ServiceError
from config.responses import (
    errorResponse,
    serviceErrorResponse,
    successResponse,
)
from config.throttling import throttled


@api_view(["GET", "PUT", "PATCH"])
@permission_classes([IsAuthenticated])
def me(request: Request) -> Response:
    """Read or update the caller's own profile."""
    if request.method == "GET":
        return successResponse(
            message="Profile retrieved successfully",
            data=ProfileSerializer(request.user).data,
        )

    try:
        user = services.update_profile(
            request.user,
            cast(dict[str, Any], request.data),
            partial=request.method == "PATCH",
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Profile updated successfully",
        data=ProfileSerializer(user).data,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def index(request: Request) -> Response:
    """List accounts, paginated, with optional filters."""
    try:
        page = services.list_accounts(request.query_params)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Users retrieved successfully",
        data={
            "count": page.total,
            "page": page.page,
            "page_size": page.page_size,
            # `PublicProfileSerializer`, not `ProfileSerializer`: the list is
            # reachable by any authenticated account, and the full shape carries
            # email and phone number. Serialising the whole table that way made
            # every logged-in user able to harvest every other user's contacts
            # by paging through it.
            "results": PublicProfileSerializer(page.users, many=True).data,
        },
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def public_profile(request: Request, user_id: uuid.UUID) -> Response:
    """Another account's public profile."""
    try:
        user = services.read_public_profile(request.user, user_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Profile retrieved successfully",
        data=PublicProfileSerializer(user).data,
    )


@throttled("register")
@api_view(["POST"])
@authentication_classes([])
def register(request: Request) -> Response:
    try:
        user = services.register_user(cast(dict[str, Any], request.data))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="User registered successfully",
        data=ProfileSerializer(user).data,
        status_code=status.HTTP_201_CREATED,
    )


@throttled("login")
@api_view(["POST"])
@authentication_classes([])
def login(request: Request) -> Response:
    try:
        user, tokens = services.login(cast(dict[str, Any], request.data))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Login successful",
        data={
            "user": ProfileSerializer(user).data,
            "tokens": tokens,
        },
    )


@api_view(["POST"])
@authentication_classes([])
def refresh(request: Request) -> Response:
    payload = cast(dict[str, Any], request.data)

    try:
        access = services.refresh_access_token(payload.get("refresh"))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Token refreshed successfully",
        data={"access": access},
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout(request: Request) -> Response:
    payload = cast(dict[str, Any], request.data)

    try:
        services.logout(request.user, request.auth, payload.get("refresh"))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(message="Logout successful")


@throttled("verification")
@api_view(["GET", "POST"])
# Multipart because the submission carries a document. DRF's default parser set
# already includes it, but naming it here says why the endpoint accepts one form
# and not JSON: a JSON body cannot carry a five-megabyte image.
@parser_classes([MultiPartParser, FormParser, JSONParser])
@permission_classes([IsAuthenticated])
def my_verification(request: Request) -> Response:
    """Read the caller's latest verification request, or open a new one.

    The account can see its own submission and ask for another; it cannot decide
    one. `verification_status` is written only by the review endpoints below.
    """
    if request.method == "GET":
        submission = services.read_latest(request.user)
        if submission is None:
            return successResponse(
                message="Verification retrieved successfully",
                data=None,
            )
        # The submission plus the two facts a client needs to explain the state:
        # the account's standing, and the retention policy the document is kept
        # under. Without the policy the client cannot say how long an identity
        # image is held, which UU 27/2022 requires to be stated.
        data = services.payload(submission)
        data["verification_status"] = request.user.verification_status
        data["account_status"] = request.user.account_status
        data["retention"] = services.retention_policy()
        return successResponse(
            message="Verification retrieved successfully",
            data=data,
        )

    try:
        submission = services.submit(request.user, cast(dict[str, Any], request.data))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Verification submitted for review",
        data=services.payload(submission),
        status_code=status.HTTP_201_CREATED,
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
        page = services.pending_for_review(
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
def approve_verification(request: Request, submission_id: uuid.UUID) -> Response:
    """Mark a submission verified, and the account with it."""
    serializer = VerificationDecisionSerializer(data=cast(dict[str, Any], request.data))
    if not serializer.is_valid():
        return errorResponse(
            message="An approval has to record whether the name matched",
            errors=cast(Any, serializer.errors),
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
            message="A rejection needs a reason",
            errors=cast(Any, serializer.errors),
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


def _sanction_payload(result: services.SanctionResult) -> dict[str, Any]:
    """The account as the acting Admin sees it after a sanction decision.

    `verification_status` is included next to `account_status` because the two are
    independent and a lift does not change the first — an Admin who restored an
    unverified account needs to see that it still cannot transact.
    """
    user = result.user
    return {
        "user": {
            "id": str(user.id),
            "username": user.username,
            "account_status": user.account_status,
            "verification_status": user.verification_status,
            "sanctioned_at": (
                user.sanctioned_at.isoformat() if user.sanctioned_at else None
            ),
            "sanction_expires_at": (
                user.sanction_expires_at.isoformat()
                if user.sanction_expires_at
                else None
            ),
        },
        "previous": {
            "account_status": result.previous_status,
            "sanctioned_at": (
                result.previous_sanctioned_at.isoformat()
                if result.previous_sanctioned_at
                else None
            ),
        },
    }


@api_view(["POST"])
@permission_classes([IsAdmin])
def suspend_user(request: Request, user_id: uuid.UUID) -> Response:
    """E-59: stop an account from transacting, reversibly."""
    try:
        result = services.suspend(
            request.user, user_id, cast(dict[str, Any], request.data)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Account suspended",
        data=_sanction_payload(result),
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def ban_user(request: Request, user_id: uuid.UUID) -> Response:
    """E-60: close the account and resolve everything other people wait on."""
    try:
        result = services.ban(request.user, user_id, cast(dict[str, Any], request.data))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    data = _sanction_payload(result)
    # Reported explicitly rather than omitted: a ban that quietly closed four
    # quests and released one assignment is a decision the Admin should see the
    # size of.
    data["resolved"] = {
        "cancelled_quests": result.cancelled_quests,
        "released_assignments": result.released_assignments,
        "closed_applications": result.closed_applications,
        # Every token stops authenticating because authentication refuses a
        # non-active account. There is no session table to count, so the count is
        # zero by construction rather than by nothing having happened.
        "sessions_revoked": 0,
    }
    return successResponse(message="Account banned", data=data)


@api_view(["POST"])
@permission_classes([IsAdmin])
def lift_sanction(request: Request, user_id: uuid.UUID) -> Response:
    """E-64: restore operating access, without verifying the account."""
    try:
        result = services.lift(
            request.user, user_id, cast(dict[str, Any], request.data)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    data = _sanction_payload(result)
    # Always 0: a lift restores the account, not the sessions. A banned user must
    # log in again, and the field exists so the response says so rather than
    # leaving it to be discovered.
    data["sessions_restored"] = 0
    return successResponse(message="Sanction lifted", data=data)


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
        submission = services.read_submission(submission_id)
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
        submission = services.read_submission(submission_id, reviewer=request.user)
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
