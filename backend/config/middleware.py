"""Request-scoped middleware that does not belong to any one app."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from config.exceptions import REQUEST_ID_HEADER, resolve_request_id


class RequestIdMiddleware:
    """Give every request a correlation id and echo it on the response.

    The id is resolved once, before the view runs, so the error envelope and the
    response header always carry the same value — including on a 2xx, which the
    error handler alone cannot cover.
    """

    def __init__(self, get_response: Callable[[Any], Any]) -> None:
        """Store the downstream request handler."""
        self.get_response = get_response

    def __call__(self, request: Any) -> Any:
        """Resolve `request.request_id` and set the `X-Request-Id` response header."""
        request.request_id = resolve_request_id(request)
        response = self.get_response(request)
        response[REQUEST_ID_HEADER] = request.request_id
        return response
