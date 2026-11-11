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
    permission_classes,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.users import services
from apps.users.permissions import IsAdmin
from apps.users.serializers import (
    ProfileSerializer,
    PublicProfileSerializer,
    VerificationRejectSerializer,
    reviewer_payload,
)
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
@permission_classes([IsAuthenticated])
def my_verification(request: Request) -> Response:
    """Read the caller's latest verification request, or open a new one.

    The account can see its own submission and ask for another; it cannot decide
    one. `verification_status` is written only by the review endpoints below.
    """
    if request.method == "GET":
        submission = services.read_latest(request.user)
        return successResponse(
            message="Verification retrieved successfully",
            data=services.payload(submission) if submission else None,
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
        page = services.pending_for_review(cast(dict[str, Any], request.query_params))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Verification queue retrieved successfully",
        data={
            "count": page["count"],
            "page": page["page"],
            "page_size": page["page_size"],
            "results": [reviewer_payload(row) for row in page["results"]],
        },
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def approve_verification(request: Request, submission_id: uuid.UUID) -> Response:
    """Mark a submission verified, and the account with it."""
    try:
        submission = services.approve(request.user, submission_id)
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

    try:
        submission = services.reject(
            request.user,
            submission_id,
            str(cleaned["reason"]),
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Verification rejected",
        data=reviewer_payload(submission),
    )
