"""The request id: minted once, attached everywhere.

One middleware, three jobs, and they are one job: make a single id that names
this request in the response header, in the error body and in every log line
written while it is being served.

**Preserving an incoming id** is what makes the id useful across a boundary. A
gateway, a mobile crash reporter or an operator with `curl` can pass
`X-Request-ID` and then search for it; minting a fresh one regardless would make
that search return nothing. The header is only adopted when it looks like an id —
see `config.request_context.is_acceptable` — because a value with a newline in it
is a log-forging attempt.

**Why it wraps the 500 path.** Django converts an unhandled exception to a
response *outside* the middleware that raised it, so a plain `__call__` would
return no response at all for a crash and the header would be missing from the
one response an operator most needs to correlate. The `except` below calls the
same function Django's own wrapper calls, then adds the header.
"""

from collections.abc import Callable

from django.core.handlers.exception import response_for_exception
from django.http import HttpRequest, HttpResponse

from config.request_context import (
    is_acceptable,
    new_request_id,
    reset_request_id,
    set_request_id,
)

HEADER = "X-Request-ID"


class RequestIDMiddleware:
    """Bind a request id for the duration of one request."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        incoming = request.headers.get(HEADER, "").strip()
        request_id = incoming if is_acceptable(incoming) else new_request_id()

        # On the request object too, so a view can name it without importing the
        # contextvar — the common case is a call site that wants to include it in
        # something it writes.
        request.request_id = request_id  # type: ignore[attr-defined]

        token = set_request_id(request_id)
        try:
            try:
                response = self.get_response(request)
            except Exception as exc:
                # Exactly what Django's own wrapper would do with this exception,
                # done here so the response exists to carry the header.
                response = response_for_exception(request, exc)

            response[HEADER] = request_id
            return response
        finally:
            reset_request_id(token)
