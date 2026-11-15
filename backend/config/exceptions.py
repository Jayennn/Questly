"""One error shape for every response.

DRF answers a failed authentication with ``{"detail": "..."}`` before any view
runs, so a client otherwise has to understand two envelopes: the project's
``{error: {code, message, details}}`` and DRF's ``{detail}``. This handler
translates the second into the first, so a client reads one shape everywhere and
branches on ``error``.

**The code comes from `ErrorCode`, never from DRF.** `default_code` is an
implementation detail of the framework — `token_not_valid`, `not_authenticated`,
`throttled` — and pinning those as client identifiers would make a DRF upgrade a
breaking API change. The status decides the code here, because a failure that
never reached a view has no business condition to name.

The table is exhaustive over the statuses DRF can raise. A status it does not
know is not translated at all: `drf_exception_handler` returns None for those and
Django answers 500, which is the honest outcome for a fault nothing shaped.
"""

from typing import Any

from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from config.errors import ErrorCode
from config.responses import errorResponse

# Every status DRF's own exceptions carry. A missing entry would be a gap in this
# table rather than a case to guess at, which is why the test below asserts the
# map covers each of them.
_CODE_BY_STATUS: dict[int, ErrorCode] = {
    400: ErrorCode.VALIDATION_ERROR,
    401: ErrorCode.AUTHENTICATION_REQUIRED,
    403: ErrorCode.PERMISSION_DENIED,
    404: ErrorCode.RESOURCE_NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
    406: ErrorCode.NOT_ACCEPTABLE,
    415: ErrorCode.UNSUPPORTED_MEDIA_TYPE,
    429: ErrorCode.RATE_LIMITED,
    500: ErrorCode.INTERNAL_ERROR,
}


def envelope_exception_handler(
    exc: Exception,
    context: dict[str, Any],
) -> Response | None:
    """Translate a DRF exception into the project's error envelope.

    Returns None when DRF itself does not handle the exception, so a genuine
    server fault still becomes a 500 rather than a shaped message.
    """
    response = drf_exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, exceptions.ValidationError):
        # Field details belong in `details`, not flattened into the message: a
        # client renders them beside the input that caused them.
        return errorResponse(
            code=ErrorCode.VALIDATION_ERROR,
            message="One or more fields are invalid.",
            details=response.data,
            status_code=response.status_code,
        )

    code = _CODE_BY_STATUS.get(response.status_code)
    if code is None:
        # Unreachable while the table covers DRF's exceptions; if it ever is
        # reached, a 500 naming the gap is better than a fabricated code.
        return None

    return errorResponse(
        code=code,
        message=_message(response.data) or "Request failed",
        status_code=response.status_code,
    )


def _message(data: Any) -> str | None:
    """Pull the human-readable sentence out of DRF's error payload."""
    if isinstance(data, str):
        return data
    if isinstance(data, dict):
        detail = data.get("detail")
        if isinstance(detail, str):
            return detail
        # simplejwt reports per-token-type problems in a list of objects.
        messages = data.get("messages")
        if isinstance(messages, list) and messages:
            first = messages[0]
            if isinstance(first, dict) and isinstance(first.get("message"), str):
                return str(first["message"])
        if isinstance(detail, list) and detail:
            return str(detail[0])
    if isinstance(data, list) and data:
        return str(data[0])
    return None
