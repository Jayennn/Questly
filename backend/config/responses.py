"""One response shape for every endpoint.

Success carries `data`; a failure carries `error`. A client branches on the
presence of `error`, never on a message.

The error shape is API-STANDARD §2:

    {"error": {"code": "...", "message": "...", "details": {}, "request_id": "..."}}

`code` is the only field a client may decide from — see `config.errors` for why
`message` is not. `details` is always an object, so a client can read it without
checking for null.

`request_id` is the same value the `X-Request-ID` response header carries and the
same one every log line written while serving the request is tagged with. It is
in the body as well as the header because a screen shows a person an error, and
"quote this id to support" only works if the id is where the screen can read it —
a browser client cannot read a response header on a cross-origin request without
the server listing it in `Access-Control-Expose-Headers`.
"""

from typing import Any

from rest_framework import status
from rest_framework.response import Response

from config.errors import ErrorCode, ServiceError
from config.request_context import current_request_id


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
                # Empty outside a request — a management command that builds an
                # envelope has no id to name, and inventing one would point at
                # nothing.
                "request_id": current_request_id(),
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
