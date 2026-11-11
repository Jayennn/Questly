"""Domain errors raised by the service layer.

A service refuses a request by raising `ServiceError`; a view translates it into
the API's error envelope. Keeping the status code on the exception is a
deliberate trade: it couples the service to HTTP, but it means a new endpoint
cannot accidentally answer 500 for a refusal the domain already understood.
"""

from collections.abc import Mapping
from typing import Any


class ServiceError(Exception):
    """A refusal that is safe to return to a client.

    `message` is user-facing English. `errors` carries per-field detail for a
    validation failure, mirroring the shape of a serializer's errors.
    """

    def __init__(
        self,
        message: str,
        status_code: int = 400,
        errors: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.errors = errors
