"""Reading custom session claims carried by Questly JWT credentials."""

from __future__ import annotations

import uuid

from rest_framework_simplejwt.tokens import Token


def session_id_from(token: Token) -> uuid.UUID | None:
    """The `sid` claim as a UUID, or None when it is absent or malformed.

    A token can be correctly signed and still carry a `sid` that is not a UUID.
    Passing that straight into `filter(id=...)` raises Django's ValidationError
    out of the view, which answers HTML 500 with no envelope; returning None
    keeps it a contract 401 instead.
    """
    raw = token.get("sid")
    if not raw:
        return None
    try:
        return uuid.UUID(str(raw))
    except (AttributeError, TypeError, ValueError):
        return None
