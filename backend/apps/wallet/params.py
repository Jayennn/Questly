"""Parsing the values a withdrawal listing carries.

Mirrors `apps/moderation/params.py`, and for the same reason: a read and its
filter must refuse a bad value identically, and neither the selector nor the view
should own the rule. Only what a read needs is here — a write validates in its
serializer, where the field names and the refusal are part of the request's
contract.

Every refusal names the offending parameter in `details` and shares
`INVALID_QUERY_PARAMETERS`: to a client these are one condition ("a query
parameter is wrong"), and the field tells it which one.
"""

from collections.abc import Collection, Mapping
from datetime import datetime
from typing import Any

from django.db.models import QuerySet
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from config.errors import ErrorCode, ServiceError

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def positive(raw: Any, *, field: str, default: int) -> int:
    """A whole number of at least 1, or `default` when absent."""
    if raw in (None, ""):
        return default
    try:
        value = int(str(raw))
    except (TypeError, ValueError) as exc:
        raise ServiceError(
            "Invalid pagination",
            400,
            {field: ["must be an integer"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        ) from exc
    if value < 1:
        raise ServiceError(
            "Invalid pagination",
            400,
            {field: ["must be at least 1"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )
    return value


def pagination(params: Mapping[str, Any]) -> tuple[int, int]:
    """`(page, page_size)`, with an oversized page capped rather than refused.

    Capping is the friendlier of the two: a client asking for 5000 rows gets 100,
    which is a page it can read, instead of an error it has to interpret.
    """
    page = positive(params.get("page"), field="page", default=1)
    page_size = min(
        positive(params.get("page_size"), field="page_size", default=DEFAULT_PAGE_SIZE),
        MAX_PAGE_SIZE,
    )
    return page, page_size


def status_filter(
    params: Mapping[str, Any],
    *,
    allowed: Collection[str],
    default: Collection[str],
) -> list[str]:
    """A comma-separated list of statuses, validated against the model's choices.

    `allowed` is the model's own enum rather than a copy: a filter value with no
    rows behind it is indistinguishable from "nothing to report", and a listing
    that silently answers an empty page for a typo is worse than one that refuses.

    An **absent** parameter takes `default`; a **present but empty** one means no
    status filter at all. The two are different requests — "the queue as it is
    normally read" and "every row regardless of state" — and collapsing them
    leaves an operator with no way to ask the second question without naming
    every status.
    """
    raw = params.get("status")
    if raw is None:
        return list(default)
    if not str(raw).strip():
        return []
    values = [part.strip() for part in str(raw).split(",") if part.strip()]
    unknown = [value for value in values if value not in allowed]
    if unknown:
        raise ServiceError(
            "Unknown status",
            400,
            {"status": [f"unknown: {', '.join(unknown)}"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )
    return values


def choice(raw: Any, *, allowed: Collection[str], field: str, default: str) -> str:
    """One of a closed set, or `default` when absent."""
    if raw in (None, ""):
        return default
    value = str(raw)
    if value not in allowed:
        raise ServiceError(
            "Invalid filter",
            400,
            {field: [f"must be one of {sorted(allowed)}"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )
    return value


def date_bounds(
    params: Mapping[str, Any],
    queryset: QuerySet,
    *,
    field: str,
    from_key: str,
    to_key: str,
) -> QuerySet:
    """Apply inclusive lower and upper bounds to a date-time field.

    Returns the queryset rather than filtering in place, because
    `QuerySet.filter()` returns a new one and never mutates: a version that only
    reassigned a local variable would validate the dates and then filter nothing,
    answering the whole queue to a caller who asked for last week's.
    """
    for key, lookup in ((from_key, f"{field}__gte"), (to_key, f"{field}__lte")):
        raw = params.get(key)
        if raw in (None, ""):
            continue
        parsed = _parsed_datetime(raw, key)
        queryset = queryset.filter(**{lookup: parsed})
    return queryset


def _parsed_datetime(raw: Any, field: str) -> datetime:
    parsed = parse_datetime(str(raw))
    if parsed is None:
        raise ServiceError(
            "Invalid date",
            400,
            {field: ["must be an ISO 8601 date-time"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed
