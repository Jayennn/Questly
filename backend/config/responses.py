"""One response shape for every endpoint.

Success carries `data`; a failure carries `error`. A client branches on the
presence of `error`, never on a message.

The error shape is API-STANDARD §2:

    {"error": {"code": "...", "message": "...", "details": {}}}

`code` is the only field a client may decide from — see `config.errors` for why
`message` is not. `details` is always an object, so a client can read it without
checking for null.
"""

from typing import Any

from rest_framework import status
from rest_framework.response import Response

from config.errors import ErrorCode, ServiceError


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
    *,
    code: ErrorCode,
    message: str,
    details: Any = None,
    status_code: int = status.HTTP_400_BAD_REQUEST,
) -> Response:
    """One refusal, in the standard's envelope.

    Keyword-only: a positional `errorResponse("message")` would read as though
    the code were optional, and it is not.
    """
    return Response(
        {
            "error": {
                "code": str(code),
                "message": message,
                "details": details if details is not None else {},
            }
        },
        status=status_code,
    )


def serviceErrorResponse(exc: ServiceError) -> Response:
    """Translate a refusal from the service layer into the error envelope.

    One translator, so every endpoint reports a domain refusal the same way and
    none of them can forget to carry the code or the field details.
    """
    return errorResponse(
        code=exc.code,
        message=exc.message,
        details=exc.details,
        status_code=exc.status_code,
    )
