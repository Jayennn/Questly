"""HTTP surface for the audit log."""

from typing import Any, cast

from rest_framework.decorators import api_view, permission_classes
from rest_framework.request import Request
from rest_framework.response import Response

from apps.audit import services
from apps.users.permissions import IsAdmin
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse


@api_view(["GET"])
@permission_classes([IsAdmin])
def index(request: Request) -> Response:
    """E-61: the log, newest first, filterable by actor, action and object."""
    try:
        page = services.read(cast(dict[str, Any], request.query_params))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Audit log retrieved successfully",
        data=page,
    )
