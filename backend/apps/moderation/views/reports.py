"""Reports: filing one, the queue, the detail, and the two decisions on it."""

import uuid
from typing import Any, cast

from django.urls import reverse
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.moderation import services
from apps.moderation.models import ModerationAction, Report
from apps.users.permissions import IsAdmin
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse
from config.throttling import throttled


def report_payload(report: Report, *, include_reporter: bool = False) -> dict[str, Any]:
    """One report.

    `reporter` is included on Admin reads only: the person who filed a report is
    not disclosed to the reported party, and the reporter already knows it is
    theirs.
    """
    payload: dict[str, Any] = {
        "id": str(report.id),
        "target_type": report.target_type,
        "target_id": str(report.target_id),
        "category": report.category,
        # The reporter's own words. Admin-only, because the reported party must
        # not learn who complained or what they said.
        "reason": report.reason if include_reporter else None,
        "status": report.status,
        "resolution": report.resolution or None,
        "resolved_by": (
            str(report.resolved_by.id) if report.resolved_by is not None else None
        ),
        "resolved_at": (report.resolved_at.isoformat() if report.resolved_at else None),
        "created_at": report.created_at.isoformat(),
    }
    if include_reporter:
        payload["reporter"] = {
            "id": str(report.reporter.id),
            "username": report.reporter.username,
        }
    return payload


@throttled("report")
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create(request: Request) -> Response:
    """E-41: file a report. Any authenticated account, at any standing."""
    try:
        report = services.create_report(
            request.user, cast(dict[str, Any], request.data)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message=("Your report has been received and will be reviewed by an Admin."),
        data={"report": report_payload(report)},
        status_code=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([IsAdmin])
def report_list(request: Request) -> Response:
    """E-42: the report queue, with counts for the dashboard tabs."""
    params = cast(dict[str, Any], request.query_params)
    try:
        page = services.list_reports(params)
        counts = services.status_counts(params)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Reports retrieved successfully",
        data={
            "count": page.count,
            "page": page.page,
            "page_size": page.page_size,
            "total_pages": ((page.count + page.page_size - 1) // page.page_size),
            "status_counts": counts,
            "results": [
                report_payload(report, include_reporter=True) for report in page.results
            ],
        },
    )


@api_view(["GET"])
@permission_classes([IsAdmin])
def report_detail(request: Request, report_id: uuid.UUID) -> Response:
    """E-43: one report, with the reporter's history and the decisions taken."""
    try:
        report = services.read_report(report_id)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    submitted = report.reporter.reports_submitted.count()
    upheld = report.reporter.reports_submitted.filter(status="resolved").count()

    data = report_payload(report, include_reporter=True)
    data["reporter"] = {
        "id": str(report.reporter.id),
        "username": report.reporter.username,
        "account_status": report.reporter.account_status,
        "verification_status": report.reporter.verification_status,
        "reports_submitted": submitted,
        "reports_upheld": upheld,
    }
    data["moderation_actions"] = [
        {
            "id": str(action.id),
            "action": action.action,
            "reason": action.reason,
            "admin_id": str(action.admin.id),
            "created_at": action.created_at.isoformat(),
        }
        for action in ModerationAction.objects.filter(report=report).select_related(
            "admin"
        )
    ]

    return successResponse(
        message="Report retrieved successfully",
        data=data,
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def forward(request: Request, report_id: uuid.UUID) -> Response:
    """E-44: send a report to the flow that can decide it."""
    try:
        report = services.forward(
            request.user, report_id, cast(dict[str, Any], request.data)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    flow = report.forwarded_to
    return successResponse(
        message="Report forwarded",
        data={
            "report": {
                "id": str(report.id),
                "status": report.status,
                "forwarded_to": report.forwarded_to,
            },
            # The link back, so the Admin interface can go straight to the
            # resource the decision has to be made on.
            #
            # Built with `reverse` rather than by hand: a hand-written path is a
            # second copy of the URLconf that no test compares against, and this
            # one had already drifted — the user-moderation route is
            # `.../moderation/`, so the old f-string pointed at a 404. `reverse`
            # also carries the API version without being told about it.
            "next_action": {
                "flow": flow,
                "resource": reverse(
                    "admin-quest-moderation"
                    if flow == "quest_moderation"
                    else "admin-user-moderation",
                    args=[report.target_id],
                ),
                "required_report_id": str(report.id),
            },
        },
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
def reject(request: Request, report_id: uuid.UUID) -> Response:
    """E-45: judge a report unfounded."""
    payload = cast(dict[str, Any], request.data)
    try:
        report = services.reject_report(
            request.user, report_id, str(payload.get("reason") or "")
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Report rejected",
        data={"report": report_payload(report)},
    )
