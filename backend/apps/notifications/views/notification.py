"""The notification inbox over HTTP (E-47 to E-49).

Three endpoints, all owner-scoped by construction: every queryset starts from
`recipient=request.user`, so a notification id that belongs to somebody else is
simply not found. There is no endpoint that creates a notification — they are a
side effect of the transitions that already exist (contract §16.2).
"""

import uuid
from typing import Any, cast

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.notifications import services
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def index(request: Request) -> Response:
    """E-47: list the caller's notifications, newest first by `seq`."""
    try:
        data = services.list_notifications(
            request.user, cast(dict[str, Any], request.query_params)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Notifications retrieved successfully",
        data=data,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def read_all(request: Request) -> Response:
    """E-49: mark every unread notification read.

    Declared before the `<uuid:notification_id>` route in `urls.py` so the path
    is unambiguous to a reader; the converter would refuse `read-all` anyway.
    """
    data = services.mark_all_read(request.user)
    return successResponse(message="Notifications marked as read", data=data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def read(request: Request, notification_id: uuid.UUID) -> Response:
    """E-48: mark one notification read. Idempotent."""
    try:
        data = services.mark_read(request.user, notification_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Notification marked as read",
        data=data,
        status_code=status.HTTP_200_OK,
    )
