"""One error shape for every response.

DRF answers a failed authentication with ``{"detail": "..."}`` before any view
runs, so a client otherwise has to understand two envelopes: the project's
``{success, message, errors}`` and DRF's ``{detail}``. This handler translates
the second into the first, so a client reads one shape everywhere and branches
on ``success``.
"""

from typing import Any

from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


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

    # An explicit code is worth keeping: a client may branch on it where the
    # message is prose, for example "token_not_valid" from simplejwt.
    code = getattr(exc, "default_code", None)
    if isinstance(exc, exceptions.ValidationError):
        # Validation details are per-field, so they belong in `errors` rather
        # than flattened into the message.
        return Response(
            {
                "success": False,
                "message": "One or more fields are invalid.",
                "errors": response.data,
            },
            status=response.status_code,
        )

    message = _message(response.data) or "Request failed"

    payload: dict[str, Any] = {"success": False, "message": message}
    if code and code != "error":
        payload["code"] = code

    return Response(payload, status=response.status_code)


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
