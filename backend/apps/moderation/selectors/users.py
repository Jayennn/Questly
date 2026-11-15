"""The accounts an Admin has to look at: the queue, grouped by account."""

from collections.abc import Mapping
from typing import Any

from django.db.models import QuerySet

from apps.moderation.models import ReportTargetType
from apps.moderation.params import choice
from apps.moderation.selectors.reports import report_rows, sorted_reported
from apps.users.enums import AccountStatus
from apps.users.models import User
from config.errors import ErrorCode


def list_reported_users(params: Mapping[str, Any]) -> dict[str, Any]:
    """E-57: accounts with reports against them, grouped by account."""
    account_status = params.get("account_status")
    eligible: QuerySet | None = None
    if account_status not in (None, ""):
        choice(
            account_status,
            AccountStatus.values,
            "account_status",
            ErrorCode.INVALID_QUERY_PARAMETERS,
        )
        # Restricted before paging, so the total matches what the filter selects.
        eligible = User.objects.filter(account_status=str(account_status)).values("id")

    ids, page, page_size, total = sorted_reported(
        ReportTargetType.USER, params, eligible=eligible
    )

    users = User.objects.in_bulk(ids)
    reports = report_rows(ReportTargetType.USER, ids)

    results = []
    for user_id in ids:
        user = users.get(user_id)
        if user is None:
            continue
        entry = reports[user_id]
        latest = entry["latest"]
        results.append(
            {
                "user": {
                    "id": str(user.id),
                    "username": user.username,
                    "account_status": user.account_status,
                    "verification_status": user.verification_status,
                },
                "report_count": entry["count"],
                "latest_report": (
                    {
                        "id": str(latest.id),
                        "category": latest.category,
                        "status": latest.status,
                        "created_at": latest.created_at.isoformat(),
                    }
                    if latest is not None
                    else None
                ),
                "account_status": user.account_status,
                "verification_status": user.verification_status,
            }
        )

    return {
        "count": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
        "results": results,
    }
