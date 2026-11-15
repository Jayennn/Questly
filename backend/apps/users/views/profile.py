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
