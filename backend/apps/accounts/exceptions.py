"""Domain and authentication error types mapped to the central error catalogue.

This module deliberately imports nothing from `rest_framework.views`: the
authentication class in `permissions.py` needs these types while DRF is still
resolving its own settings, and importing the view layer there would be a cycle.

`ApiError` is the only constructor. It resolves the HTTP status from the
catalogue in `config.error_catalogue` instead of accepting one, so a raise site
names a code and a message and cannot restate — or contradict — the status
registered for that code.
"""

from __future__ import annotations

from typing import Any

from rest_framework.exceptions import APIException, AuthenticationFailed

from config.error_catalogue import RETIRED_CODES, ErrorCode, statuses_for


class ApiError(APIException):
    """A contract error carrying a stable machine-readable code.

    The code must exist in the catalogue of `config.error_catalogue`, and its status
    is derived from that catalogue rather than supplied by the caller. Checking
    here — rather than trusting every call site — is what keeps a code from
    acquiring a second meaning: a typo fails where it is written, and a wrong
    status is not expressible.
    """

    def __init__(
        self,
        code: str,
        message: str,
        *,
        on: str | None = None,
        details: list[dict[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Validate the error code, resolve its HTTP status, and attach metadata."""
        member = ErrorCode.__members__.get(code)
        if member is None:
            raise ValueError(f"{code!r} is not in the error catalogue")
        if member in RETIRED_CODES:
            raise ValueError(f"{code!r} is retired and must never be emitted")
        self.code = code
        self.message = message
        # A code registered with more than one HTTP status needs the call site
        # to name the operation path; `statuses_for` refuses to guess.
        self.status_code = statuses_for(member, on=on)
        self.details = details
        self.headers = headers or {}
        super().__init__(detail=message)


class AuthenticationRequired(AuthenticationFailed):
    """No usable credential was presented."""

    code = "AUTHENTICATION_REQUIRED"


class TokenRevoked(AuthenticationFailed):
    """The session bound to this token no longer exists."""

    code = "TOKEN_REVOKED"


class TokenExpired(AuthenticationFailed):
    """The credential is past its expiry."""

    code = "TOKEN_EXPIRED"


class SessionTerminated(AuthenticationFailed):
    """The account was banned; every outstanding token is refused."""

    code = "SESSION_TERMINATED"
