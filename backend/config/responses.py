from typing import Any

from rest_framework import status
from rest_framework.response import Response

from config.errors import ServiceError


def successResponse(
    message: str,
    data: Any = None,
    status_code: int = status.HTTP_200_OK,
) -> Response:
    return Response(
        {
            "success": True,
            "message": message,
            "data": data,
        },
        status=status_code,
    )


def errorResponse(
    message: str,
    errors: Any = None,
    status_code: int = status.HTTP_400_BAD_REQUEST,
) -> Response:
    payload: dict[str, Any] = {
        "success": False,
        "message": message,
    }
    if errors is not None:
        payload["errors"] = errors
    return Response(payload, status=status_code)


def serviceErrorResponse(exc: ServiceError) -> Response:
    """Translate a refusal from the service layer into the error envelope.

    One translator, so every endpoint reports a domain refusal the same way and
    none of them can forget to carry the field errors.
    """
    return errorResponse(
        message=exc.message,
        errors=exc.errors,
        status_code=exc.status_code,
    )
