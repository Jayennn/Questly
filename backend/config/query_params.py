"""Query parameter parsing shared by every list endpoint.

A list endpoint answers `400 VALIDATION_ERROR` for a parameter it cannot use,
and every endpoint must say so in the same shape, naming the offending
parameter. These helpers exist so that rule is written once: a module that
parses its own query strings ends up with its own idea of what "invalid" means.
"""

from __future__ import annotations

from collections.abc import Set as AbstractSet
from datetime import UTC, datetime
from typing import Any

from rest_framework.request import Request

from apps.accounts.exceptions import ApiError


def invalid_param(field: str, issue: str) -> ApiError:
    """Build the one error shape a rejected query parameter always produces."""
    return ApiError(
        "VALIDATION_ERROR",
        "One or more query parameters are invalid.",
        details=[{"field": field, "issue": issue}],
    )


def split_enum_param(request: Request, name: str, allowed: AbstractSet[str]) -> list[str]:
    """Read a repeated or comma-separated parameter and keep only known values.

    Both spellings are accepted because a client building a query string by hand
    and a client using a repeated parameter are asking the same question. An
    unknown value is refused rather than ignored: silently dropping a filter
    would answer with a wider result set than the caller requested.
    """
    items: list[str] = []
    for raw in request.query_params.getlist(name):
        for part in raw.split(","):
            cleaned = part.strip()
            if cleaned:
                items.append(cleaned)
    unknown = [item for item in items if item not in allowed]
    if unknown:
        raise invalid_param(name, f"contains unsupported value {unknown[0]!r}")
    return items


def parse_datetime_param(request: Request, name: str) -> datetime | None:
    """Read an ISO 8601 bound, or `None` when the parameter is absent.

    A naive timestamp is read as UTC rather than rejected, because a client
    filtering a window has already told us what it means and the stored values
    are UTC.
    """
    raw = request.query_params.get(name)
    if raw is None:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise invalid_param(name, "must be a valid ISO 8601 datetime") from exc
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def parse_window(
    request: Request, from_name: str, to_name: str
) -> tuple[datetime | None, datetime | None]:
    """Read an inclusive time window, refusing one that ends before it starts.

    Every list endpoint that accepts a window needs the same three answers: the
    lower bound, the upper bound, and what a reversed pair means. Keeping the
    comparison here is what stops a fourth endpoint from accepting a window it can
    never match and answering with an empty page instead of an error.
    """
    start = parse_datetime_param(request, from_name)
    end = parse_datetime_param(request, to_name)
    if start is not None and end is not None and start > end:
        raise invalid_param(from_name, f"must not be after {to_name}")
    return start, end


def parse_bool_param(request: Request, name: str) -> bool | None:
    """Read a boolean parameter, or `None` when it is absent.

    Only the two spellings a query string can mean unambiguously are accepted;
    `1`, `yes`, and `on` are refused so that a typo cannot silently widen a
    filter into "everything".
    """
    raw = request.query_params.get(name)
    if raw is None:
        return None
    lowered = raw.strip().lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    raise invalid_param(name, "must be 'true' or 'false'")


def parse_sort_param(request: Request, name: str, allowed: AbstractSet[str], default: str) -> str:
    """Read a sort selector and refuse one this endpoint cannot honour.

    The allowed set is the endpoint's, because a sort key that does not exist in
    the ordering would silently return an arbitrary order.
    """
    raw: Any = request.query_params.get(name, default)
    if raw not in allowed:
        raise invalid_param(name, f"must be one of: {', '.join(sorted(allowed))}")
    return str(raw)
