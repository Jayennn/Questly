"""The aggregation both reported-target queues are built on.

A queue lists *targets* ordered by their reports, not reports ordered by anything
of their own: `-report_count` has no column on `Quest` or `User` to sort by, so
the ordering happens in Python over a grouped query. That is why this sits here
rather than as a filter on the target's own queryset.

Both queues need the same two things, so both take them from here — the target
ids with live reports, ordered and paged, and the per-target report summary that
fills each row.
"""

import uuid
from collections.abc import Mapping
from typing import Any

from django.db.models import Count, Max, QuerySet

from apps.moderation.models import Report, ReportCategory, ReportStatus
from apps.moderation.params import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    choice,
    date_range,
    positive,
    status_list,
)
from config.errors import ErrorCode, ServiceError


def report_rows(target_type: str, target_ids: list[uuid.UUID]) -> dict:
    """Reports per target, with the newest one, in two queries."""
    if not target_ids:
        return {}

    rows = (
        Report.objects.filter(target_type=target_type, target_id__in=target_ids)
        .values("target_id")
        .annotate(count=Count("id"), latest=Max("created_at"))
    )
    latest_ids = {row["target_id"]: row["latest"] for row in rows}
    latest = {}
    for report in Report.objects.filter(
        target_type=target_type,
        target_id__in=list(latest_ids),
        created_at__in=list(latest_ids.values()),
    ):
        latest.setdefault(report.target_id, report)

    return {
        row["target_id"]: {
            "count": row["count"],
            "latest": latest.get(row["target_id"]),
        }
        for row in rows
    }


def sorted_reported(
    target_type: str,
    params: Mapping[str, Any],
    *,
    eligible: QuerySet | None = None,
) -> tuple[list[uuid.UUID], int, int, int]:
    """The target ids with live reports, ordered and paged.

    Sorting happens here rather than in a query over `Quest` because the ordering
    key is a property of the reports, not of the target: `-report_count` has no
    column to sort a quest by.

    `eligible` restricts the targets before paging, not after. Filtering the page
    afterwards would give a total that counts rows the caller will never see — a
    deleted quest still counted, an account of the wrong status still counted —
    and the page size would then be a lie.
    """
    queryset = Report.objects.filter(target_type=target_type)
    if eligible is not None:
        queryset = queryset.filter(target_id__in=eligible)

    statuses = status_list(params, ReportStatus.OPEN)
    # The default is the two live statuses together, which is why this read
    # differs from `list_reports`: a moderation queue shows everything not yet
    # decided, not only the untriaged.
    if params.get("status") in (None, ""):
        statuses = [ReportStatus.OPEN, ReportStatus.FORWARDED]
    queryset = queryset.filter(status__in=statuses)

    category = params.get("category")
    if category not in (None, ""):
        choice(
            category,
            ReportCategory.values,
            "category",
            ErrorCode.INVALID_QUERY_PARAMETERS,
        )
        queryset = queryset.filter(category=category)

    queryset = date_range(params, queryset)

    rows = list(
        queryset.values("target_id")
        .annotate(count=Count("id"), newest=Max("created_at"))
        .order_by()
    )

    sort = str(params.get("sort") or "-report_count")
    if sort == "report_count":
        rows.sort(key=lambda row: (row["count"], str(row["target_id"])))
    elif sort == "-report_count":
        rows.sort(key=lambda row: (-row["count"], str(row["target_id"])))
    elif sort == "created_at":
        rows.sort(key=lambda row: (row["newest"], str(row["target_id"])))
    elif sort == "-created_at":
        rows.sort(key=lambda row: (row["newest"], str(row["target_id"])), reverse=True)
    else:
        raise ServiceError(
            "Unknown sort",
            400,
            {
                "sort": [
                    "must be one of 'report_count', '-report_count', "
                    "'created_at', '-created_at'"
                ]
            },
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )

    page = positive(params.get("page"), 1)
    page_size = min(positive(params.get("page_size"), DEFAULT_PAGE_SIZE), MAX_PAGE_SIZE)
    window = rows[(page - 1) * page_size : page * page_size]
    return [row["target_id"] for row in window], page, page_size, len(rows)
