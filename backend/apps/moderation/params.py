"""Parsing the values a request carries.

Both layers refuse a bad value the same way, and the message a client sees must
not depend on whether the endpoint reads or writes. So these helpers live beside
neither layer: `apps.moderation.services` and `apps.moderation.selectors` both
import them, and neither imports the other.

A `404`-shaped rule lives in the services rather than here — this module knows
nothing about what a value refers to, only whether it is the right shape.
"""

import uuid
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from django.db.models import QuerySet
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.moderation.models import ReportStatus
from config.errors import ErrorCode, ServiceError

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

# How long a reason has to be. A report and a decision both quote the reporter's
# or the Admin's words back to a client, so the bounds are part of the contract
# rather than an implementation detail.
MIN_REASON_LENGTH = 10
MAX_REPORT_REASON = 1000
MAX_DECISION_REASON = 500


def text(raw: Any, *, field: str, minimum: int, maximum: int, code: ErrorCode) -> str:
    """A free-text field, or a refusal naming its bounds.

    `code` is a parameter rather than a constant because this helper validates a
    report's reason and a quest's deletion reason, and those are different
    conditions. The shape check is the same; what it means to the caller is not.
    """
    if not isinstance(raw, str):
        raise ServiceError("Report invalid", 400, {field: ["is required"]}, code=code)
    cleaned = raw.strip()
    if not minimum <= len(cleaned) <= maximum:
        raise ServiceError(
            "Report invalid",
            400,
            {field: [f"must be {minimum} to {maximum} characters"]},
            code=code,
        )
    return cleaned


def uuid_value(raw: Any, field: str, code: ErrorCode) -> uuid.UUID:
    try:
        return uuid.UUID(str(raw))
    except (TypeError, ValueError) as exc:
        raise ServiceError(
            "Report invalid", 400, {field: ["must be a UUID"]}, code=code
        ) from exc


def choice(raw: Any, allowed: Any, field: str, code: ErrorCode) -> str:
    """One of a closed set.

    `code` is a parameter because the same helper validates a request body and a
    query filter: a malformed `target_type` in a report is a bad report, while a
    malformed `account_status` in a listing is a bad query parameter. One code
    cannot describe both.
    """
    if not isinstance(raw, str) or raw not in allowed:
        raise ServiceError(
            "Report invalid",
            400,
            {field: [f"must be one of {sorted(allowed)}"]},
            code=code,
        )
    return raw


def positive(raw: Any, default: int) -> int:
    if raw in (None, ""):
        return default
    try:
        value = int(str(raw))
    except (TypeError, ValueError) as exc:
        raise ServiceError(
            "Invalid pagination",
            400,
            {"page": ["must be an integer"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        ) from exc
    if value < 1:
        raise ServiceError(
            "Invalid pagination",
            400,
            {"page": ["must be at least 1"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )
    return value


def status_list(params: Mapping[str, Any], default: str) -> list[str]:
    raw = params.get("status")
    if raw in (None, ""):
        return [default]
    values = [part.strip() for part in str(raw).split(",") if part.strip()]
    unknown = [value for value in values if value not in ReportStatus.values]
    if unknown:
        raise ServiceError(
            "Unknown status",
            400,
            {"status": [f"unknown: {', '.join(unknown)}"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )
    return values


def date_range(
    params: Mapping[str, Any], queryset: QuerySet, *, field: str = "created_at"
) -> QuerySet:
    """Apply the inclusive `created_from`/`created_to` bounds.

    Returns the queryset rather than filtering in place, because `QuerySet.filter()`
    returns a new one and never mutates. A version that only reassigned its local
    variable validated the dates, refused a malformed one, and then filtered
    nothing — an Admin asking for "reports since Monday" silently got the whole
    queue, with no way to tell.

    Lives here rather than in a layer because the queue and the grouped listings
    both filter on the same two parameters, and a service importing a selector (or
    the reverse) would invert the layering for one helper.
    """
    for key, lookup in (
        ("created_from", f"{field}__gte"),
        ("created_to", f"{field}__lte"),
    ):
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
