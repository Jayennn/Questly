"""The one renderer that turns any exception into the standard JSON error envelope.

The code catalogue lives in `config.error_catalogue`; this module only decides
how an exception reaches the wire. `apps.accounts.exceptions.ApiError` is the
type endpoints raise.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Mapping
from typing import Any

from rest_framework.exceptions import (
    AuthenticationFailed,
    MethodNotAllowed,
    NotAuthenticated,
    NotFound,
    ParseError,
    PermissionDenied,
    Throttled,
    UnsupportedMediaType,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler

from apps.accounts.exceptions import ApiError
from config.error_catalogue import ErrorCode, statuses_for

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-Id"
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")


def resolve_request_id(request: Any) -> str:
    """Return the correlation id for one request.

    A client-supplied id is echoed only when it fits the header bound, so a
    caller cannot push arbitrary text (newlines included) into every log line;
    anything else is replaced by a generated id.
    """
    existing = getattr(request, "request_id", None)
    if isinstance(existing, str) and REQUEST_ID_PATTERN.match(existing):
        return existing
    headers: Mapping[str, str] = getattr(request, "headers", {}) or {}
    supplied = headers.get(REQUEST_ID_HEADER) or ""
    if REQUEST_ID_PATTERN.match(supplied):
        return supplied
    return str(uuid.uuid4())


def serializer_details(errors: Any, prefix: str = "") -> list[dict[str, Any]]:
    """Flatten serializer errors into `{field, issue}` entries.

    Nested objects use dot notation (`location.latitude`); arrays use a
    zero-based bracket (`evidence_files[0].file`). Every failing field is
    reported in one response, and several issues on one field are several
    entries.
    """
    return _flatten(errors, prefix.rstrip("."))


def _flatten(errors: Any, name: str) -> list[dict[str, Any]]:
    """Recursively flatten nested validation error structures into `{field, issue}`."""
    if isinstance(errors, Mapping):
        details: list[dict[str, Any]] = []
        for field, value in errors.items():
            child = f"{name}.{field}" if name else str(field)
            details.extend(_flatten(value, child))
        return details
    if isinstance(errors, list | tuple):
        details = []
        for index, value in enumerate(errors):
            if isinstance(value, Mapping | list | tuple):
                details.extend(_flatten(value, f"{name}[{index}]"))
            else:
                details.append({"field": name or "non_field_errors", "issue": str(value)})
        return details
    return [{"field": name or "non_field_errors", "issue": str(errors)}]


def error_body(code: str, message: str, details: Any, request_id: str) -> dict[str, dict[str, Any]]:
    """Build the standard error envelope with one top-level key and four members."""
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details,
            "request_id": request_id,
        }
    }


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """Render every exception in the standard error envelope, including a 500."""
    request = context.get("request")
    request_id = resolve_request_id(request)
    response = exception_handler(exc, context)
    if response is None:
        return internal_error(exc, request, request_id)

    if isinstance(exc, ApiError):
        response.data = error_body(exc.code, exc.message, exc.details, request_id)
        for header, value in exc.headers.items():
            response[header] = value
        return response

    if isinstance(exc, Throttled):
        wait_seconds = getattr(exc, "wait", None)
        wait = int(wait_seconds) if wait_seconds is not None else None
        response.data = error_body(
            ErrorCode.RATE_LIMITED,
            "Too many requests. Try again later.",
            [{"retry_after_seconds": wait}] if wait is not None else None,
            request_id,
        )
        return response

    if isinstance(exc, ValidationError):
        response.data = error_body(
            ErrorCode.VALIDATION_ERROR,
            "One or more fields are invalid.",
            serializer_details(exc.detail),
            request_id,
        )
        return response

    details: list[dict[str, Any]] | None = None
    if isinstance(exc, NotAuthenticated):
        code, message = (
            ErrorCode.AUTHENTICATION_REQUIRED,
            "Authentication is required.",
        )
    elif isinstance(exc, AuthenticationFailed):
        code = getattr(exc, "code", None) or ErrorCode.AUTHENTICATION_REQUIRED
        message = "The presented credential is not valid."
    elif isinstance(exc, PermissionDenied):
        code = getattr(exc, "code", None) or ErrorCode.FORBIDDEN_RESOURCE
        message = "This action is not permitted for this account."
    elif isinstance(exc, NotFound):
        code, message = (
            ErrorCode.RESOURCE_NOT_FOUND,
            "The requested resource does not exist.",
        )
    elif isinstance(exc, ParseError):
        # 400 covers a malformed body. The framework status is already 400 and
        # VALIDATION_ERROR maps to 400, so the pair holds.
        code = ErrorCode.VALIDATION_ERROR
        message = "The request body is not valid JSON."
        details = [{"field": "body", "issue": "must be well-formed JSON"}]
    elif isinstance(exc, UnsupportedMediaType):
        # 415 maps to UNSUPPORTED_FILE_TYPE.
        code = ErrorCode.UNSUPPORTED_FILE_TYPE
        message = "The request content type is not accepted."
    elif isinstance(exc, MethodNotAllowed):
        # The error catalogue does not emit 405, so the API maps unsupported
        # methods to 400 VALIDATION_ERROR. The request is understood but not
        # permitted for this resource, which is a validation failure on the
        # method rather than an internal fault.
        code = ErrorCode.VALIDATION_ERROR
        message = "This method is not supported for this resource."
        details = [{"field": "method", "issue": "is not allowed here"}]
    else:
        # A refusal the catalogue has no code for is a defect in this handler,
        # not a client error: report it as the 500 it is, with a 500 status.
        return internal_error(exc, request, request_id)

    response.status_code = statuses_for(code)
    response.data = error_body(code, message, details, request_id)
    return response


def internal_error(exc: Exception, request: Any, request_id: str) -> Response:
    """A 500 in the envelope: the trace stays in the log, never in the body."""
    path = getattr(request, "path", "") if request is not None else ""
    logger.exception("Unhandled exception request_id=%s path=%s", request_id, path, exc_info=exc)
    return internal_error_response(request_id)


def internal_error_response(request_id: str) -> Response:
    """Render a 500 without logging.

    `handler500` runs after Django has already logged the real traceback, so it
    must not log a second, fabricated one on top of it.
    """
    return Response(
        error_body(
            ErrorCode.INTERNAL_ERROR,
            "The request could not be completed.",
            None,
            request_id,
        ),
        status=500,
    )
