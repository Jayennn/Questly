"""The request id, and where it lives.

`contextvars` rather than a thread local, and rather than passing the id down
through every function: a log line written four layers below the view has to be
able to name the request it belongs to, and the alternative — threading an
argument through every service call — is a change to every signature in the
project for a value none of them uses.

A `ContextVar` is the right primitive because it follows the execution context
the way a thread local follows a thread, and it also does the right thing under
async, where two requests share a thread and a thread local would leak one
request's id into the other's logs.
"""

import uuid
from contextvars import ContextVar

# Set by `RequestIDMiddleware` for the duration of one request. Empty outside a
# request — a management command, a shell — which is why `current_request_id`
# returns `""` rather than raising: a log line from a sweep is still a log line.
_request_id: ContextVar[str] = ContextVar("request_id", default="")

# What an incoming header may look like. A request id ends up in a log line, a
# response header and an error body, so a value carrying newlines, quotes or
# control characters is a log-forging attempt rather than an id. Rejected values
# are replaced with a fresh one rather than sanitised: the caller's id was not
# usable, and quietly mangling it would make two different requests look related.
_MAX_LENGTH = 64
_ALLOWED = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._"
)


def is_acceptable(value: str) -> bool:
    """Whether an id from a client may be adopted as this request's id."""
    return 0 < len(value) <= _MAX_LENGTH and set(value) <= _ALLOWED


def new_request_id() -> str:
    """A fresh id: UUID4, in its canonical hyphenated form."""
    return str(uuid.uuid4())


def set_request_id(value: str) -> object:
    """Bind an id to the current context; returns the token to reset with."""
    return _request_id.set(value)


def reset_request_id(token: object) -> None:
    """Restore the previous binding. Always called in a `finally`."""
    _request_id.reset(token)  # type: ignore[arg-type]


def current_request_id() -> str:
    """The id of the request being served, or `""` outside one."""
    return _request_id.get()
