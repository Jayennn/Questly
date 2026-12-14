"""The caller's own profile, and another account's public one."""

import uuid
from typing import Any, cast

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.users import selectors, services
from apps.users.serializers import ProfileSerializer, PublicProfileSerializer
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse


@api_view(["GET", "PUT", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def me(request: Request) -> Response:
    """Read, update, or close the caller's own account.

    `DELETE` deactivates rather than removes: quests, ledger postings, audit
    entries and the identity-document retention rule all reference the row, so a
    hard delete is either refused by a foreign key or takes a financial history
    with it. The account stops authenticating either way.
    """
    if request.method == "GET":
        return successResponse(
            message="Profile retrieved successfully",
            data=ProfileSerializer(request.user).data,
        )

    if request.method == "DELETE":
        payload = cast(dict[str, Any], request.data)
        try:
            user = services.deactivate_account(request.user, payload.get("password"))
        except ServiceError as exc:
            return serviceErrorResponse(exc)

        return successResponse(
            message="Account deactivated",
            data={"account_status": user.account_status},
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


@api_view(["POST", "DELETE"])
@permission_classes([IsAuthenticated])
def avatar(request: Request) -> Response:
    """Replace or remove the caller's profile photo.

    One path for both verbs: the photo is a single resource, and a client that
    uploads then removes it uses the same address. The response is the whole
    profile, so a screen updates its cache without a second read.
    """
    if request.method == "DELETE":
        user = services.clear_avatar(request.user)
        return successResponse(
            message="Avatar removed",
            data=ProfileSerializer(user).data,
        )

    # DRF merges multipart files into `request.data`, so one lookup covers both
    # a real upload and a malformed body that has no file at all.
    uploaded = cast(dict[str, Any], request.data).get("file")
    try:
        user = services.set_avatar(request.user, uploaded)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Avatar updated",
        data=ProfileSerializer(user).data,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def public_profile(request: Request, user_id: uuid.UUID) -> Response:
    """Another account's public profile."""
    try:
        user = selectors.read_public_profile(request.user, user_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Profile retrieved successfully",
        data=PublicProfileSerializer(user).data,
    )
