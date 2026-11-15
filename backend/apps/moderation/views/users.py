"""User moderation: the reported accounts queue, and the one-account detail."""

import uuid
from typing import Any, cast

from rest_framework.decorators import api_view, permission_classes
from rest_framework.request import Request
from rest_framework.response import Response

from apps.moderation import selectors, services
from apps.users.permissions import IsAdmin
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse


@api_view(["GET"])
@permission_classes([IsAdmin])
def reported_users(request: Request) -> Response:
    """E-57: accounts with live reports, grouped."""
    try:
        page = selectors.list_reported_users(cast(dict[str, Any], request.query_params))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Reported users retrieved successfully",
        data=page,
    )


@api_view(["GET"])
@permission_classes([IsAdmin])
def user_detail(request: Request, user_id: uuid.UUID) -> Response:
    """E-58: one account, as an Admin judging a report sees it."""
    try:
        data = services.read_user_for_moderation(user_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="User retrieved for moderation",
        data=data,
    )
