"""Reports, and the Admin decisions that resolve them.

Two rules shape this module:

1. **A report may only name something the reporter can see.** Otherwise the form
   is an existence oracle: POST a UUID, learn from the 404 whether it is real.
2. **A decision resolves a report only when the decision names it.** An Admin may
   act on their own observation — that decision resolves no report — and a report
   that names a decision it did not produce would make the audit trail claim
   something nobody decided.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.db.models import Count, QuerySet
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.models import AuditAction
from apps.moderation.models import (
    ModerationAction,
    ModerationActionType,
    Report,
    ReportCategory,
    ReportResolution,
    ReportStatus,
    ReportTargetType,
)
from apps.moderation.params import (
    DEFAULT_PAGE_SIZE,
    MAX_DECISION_REASON,
    MAX_PAGE_SIZE,
    MAX_REPORT_REASON,
    MIN_REASON_LENGTH,
    choice,
    date_range,
    positive,
    status_list,
    text,
    uuid_value,
)
from apps.quests.enums import QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.users.models import User
from config.errors import ErrorCode, ServiceError

# --------------------------------------------------------------------- reports


@dataclass(frozen=True)
class ReportPage:
    count: int
    page: int
    page_size: int
    results: list[Report]


def _target_visible_to(reporter: User, target_type: str, target_id: uuid.UUID) -> None:
    """Refuse a target the reporter could not already see.

    A `404` rather than a `403` in every case: the answer must not distinguish
    "this does not exist" from "this is not yours", or the report form becomes a
    way to enumerate the database.
    """
    if target_type == ReportTargetType.QUEST:
        # `objects` already excludes deleted rows: a deleted quest is not
        # reportable, because it is not visible to anyone.
        quest = Quest.objects.filter(id=target_id).select_related("quest_giver").first()
        if quest is None:
            raise ServiceError(
                "Target not found", 404, code=ErrorCode.REPORT_TARGET_NOT_FOUND
            )

        is_owner = quest.quest_giver.id == reporter.id
        is_participant = QuestApplication.objects.filter(
            quest=quest, adventurer=reporter
        ).exists()
        if not (is_owner or is_participant or quest.status == QuestStatus.OPEN):
            raise ServiceError(
                "Target not found", 404, code=ErrorCode.REPORT_TARGET_NOT_FOUND
            )
        return

    if target_type == ReportTargetType.USER:
        if not User.objects.filter(id=target_id).exists():
            raise ServiceError(
                "Target not found", 404, code=ErrorCode.REPORT_TARGET_NOT_FOUND
            )
        return

    # `message` is a legal enum value with nothing behind it: chat does not exist
    # in this build. Refusing with the same 404 as a missing target keeps the
    # answer honest — there is no message to report — and keeps the enum
    # accepted rather than rejecting a value the contract defines.
    raise ServiceError("Target not found", 404, code=ErrorCode.REPORT_TARGET_NOT_FOUND)


def create_report(reporter: User, data: Mapping[str, Any]) -> Report:
    """E-41: file a complaint.

    No notification to the reported party, and no audit entry: informing a suspect
    would defeat the purpose, and the audit trail starts when an Admin acts.
    """
    target_type = choice(
        data.get("target_type"),
        ReportTargetType.values,
        "target_type",
        ErrorCode.REPORT_INVALID,
    )
    target_id = uuid_value(data.get("target_id"), "target_id", ErrorCode.REPORT_INVALID)
    category = choice(
        data.get("category"),
        ReportCategory.values,
        "category",
        ErrorCode.REPORT_INVALID,
    )
    reason = text(
        data.get("reason"),
        field="reason",
        minimum=MIN_REASON_LENGTH,
        maximum=MAX_REPORT_REASON,
        code=ErrorCode.REPORT_INVALID,
    )

    if target_type == ReportTargetType.USER and target_id == reporter.id:
        raise ServiceError(
            "You cannot report yourself", 403, code=ErrorCode.SELF_REPORT_PROHIBITED
        )

    _target_visible_to(reporter, target_type, target_id)

    existing = Report.objects.filter(
        reporter=reporter,
        target_type=target_type,
        target_id=target_id,
        status__in=(ReportStatus.OPEN, ReportStatus.FORWARDED),
    ).exists()
    if existing:
        raise ServiceError(
            "You have already reported this and it is still being reviewed",
            409,
            code=ErrorCode.REPORT_ALREADY_OPEN,
        )

    return Report.objects.create(
        reporter=reporter,
        target_type=target_type,
        target_id=target_id,
        category=category,
        reason=reason,
    )


def _page(params: Mapping[str, Any], queryset: QuerySet) -> tuple[int, int, int]:
    page = positive(params.get("page"), 1)
    page_size = min(positive(params.get("page_size"), DEFAULT_PAGE_SIZE), MAX_PAGE_SIZE)
    return page, page_size, queryset.count()


def list_reports(params: Mapping[str, Any]) -> ReportPage:
    """E-42: the report queue, with per-status counts for the dashboard tabs."""
    queryset = Report.objects.select_related("reporter")

    statuses = status_list(params, ReportStatus.OPEN)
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

    target_type = params.get("target_type")
    if target_type not in (None, ""):
        choice(
            target_type,
            ReportTargetType.values,
            "target_type",
            ErrorCode.INVALID_QUERY_PARAMETERS,
        )
        queryset = queryset.filter(target_type=target_type)

    # Documented as inclusive bounds on the queue since the endpoint existed, and
    # not applied until now: the parameters were accepted and silently ignored.
    queryset = date_range(params, queryset)

    page, page_size, total = _page(params, queryset)
    results = list(queryset[(page - 1) * page_size : page * page_size])

    return ReportPage(count=total, page=page, page_size=page_size, results=results)


def status_counts(params: Mapping[str, Any]) -> dict[str, int]:
    """Counts per status over the same filters except `status` and `page`.

    This is what lets the dashboard tabs show their own badges without four more
    calls, and why the counts are computed from the unfiltered-by-status set.
    """
    queryset = Report.objects.all()

    category = params.get("category")
    if category not in (None, ""):
        queryset = queryset.filter(category=category)

    target_type = params.get("target_type")
    if target_type not in (None, ""):
        queryset = queryset.filter(target_type=target_type)

    counts = dict.fromkeys(ReportStatus.values, 0)
    for row in queryset.values("status").annotate(total=Count("id")):
        counts[str(row["status"])] = row["total"]
    return counts


def read_report(report_id: uuid.UUID) -> Report:
    report = (
        Report.objects.select_related("reporter", "resolved_by")
        .filter(id=report_id)
        .first()
    )
    if report is None:
        raise ServiceError("Report not found", 404, code=ErrorCode.REPORT_NOT_FOUND)
    return report


def _locked_report(report_id: uuid.UUID) -> Report:
    report = Report.objects.select_for_update().filter(id=report_id).first()
    if report is None:
        raise ServiceError("Report not found", 404, code=ErrorCode.REPORT_NOT_FOUND)
    if report.status in (ReportStatus.RESOLVED, ReportStatus.REJECTED):
        raise ServiceError(
            "That report has already been handled",
            409,
            code=ErrorCode.REPORT_ALREADY_HANDLED,
        )
    return report


def forward(admin: User, report_id: uuid.UUID, data: Mapping[str, Any]) -> Report:
    """E-44: send a report to the flow that can decide it."""
    destination = choice(
        data.get("destination"),
        {"quest_moderation", "user_moderation"},
        "destination",
        ErrorCode.REPORT_INVALID,
    )

    expected = {
        ReportTargetType.QUEST: "quest_moderation",
        ReportTargetType.USER: "user_moderation",
    }

    with transaction.atomic():
        report = _locked_report(report_id)

        wanted = expected.get(report.target_type)
        if wanted is None or wanted != destination:
            # A message target cannot be forwarded: it is handled in place, and
            # this build has no messages at all.
            raise ServiceError(
                "That destination does not match this report's target",
                409,
                code=ErrorCode.REPORT_FORWARD_TARGET_MISMATCH,
            )

        report.status = ReportStatus.FORWARDED
        report.forwarded_to = destination
        report.forwarded_at = timezone.now()
        report.save(update_fields=["status", "forwarded_to", "forwarded_at"])

        ModerationAction.objects.create(
            admin=admin,
            report=report,
            action=ModerationActionType.REPORT_FORWARDED,
            target_type=report.target_type,
            target_id=report.target_id,
            reason=str(data.get("note") or "")[:MAX_DECISION_REASON],
        )
        audit.record(
            action=AuditAction.REPORT_FORWARDED,
            object_type="report",
            object_id=report.id,
            actor=admin,
            metadata={"destination": destination},
        )

    return report


def reject_report(admin: User, report_id: uuid.UUID, reason: str) -> Report:
    """E-45: judge a report unfounded, or record a "no violation" verdict."""
    cleaned = text(
        reason,
        field="reason",
        minimum=MIN_REASON_LENGTH,
        maximum=MAX_DECISION_REASON,
        code=ErrorCode.REPORT_INVALID,
    )

    with transaction.atomic():
        report = _locked_report(report_id)

        report.status = ReportStatus.REJECTED
        report.resolution = ReportResolution.NO_VIOLATION
        report.resolved_by = admin
        report.resolved_at = timezone.now()
        report.save(
            update_fields=["status", "resolution", "resolved_by", "resolved_at"]
        )

        ModerationAction.objects.create(
            admin=admin,
            report=report,
            action=ModerationActionType.REPORT_REJECTED,
            target_type=report.target_type,
            target_id=report.target_id,
            reason=cleaned,
        )
        audit.record(
            action=AuditAction.REPORT_REJECTED,
            object_type="report",
            object_id=report.id,
            actor=admin,
            metadata={"reason": cleaned},
        )

    return report


def resolve_for_decision(
    admin: User,
    report_id: uuid.UUID | None,
    *,
    resolution: str,
    target_type: str,
    target_id: uuid.UUID,
    reason: str = "",
) -> Report | None:
    """Close the report a decision names, if it names one.

    The contract's R-12 rule: a decision without a report resolves none, and a
    decision naming a report must target the same object. Anything looser lets an
    Admin close a report about somebody else by acting on this one.
    """
    if report_id is None:
        return None

    report = _locked_report(report_id)

    if report.target_type != target_type or report.target_id != target_id:
        raise ServiceError(
            "That report is about a different object",
            409,
            code=ErrorCode.REPORT_TARGET_MISMATCH,
        )

    report.status = ReportStatus.RESOLVED
    report.resolution = resolution
    report.resolved_by = admin
    report.resolved_at = timezone.now()
    report.save(update_fields=["status", "resolution", "resolved_by", "resolved_at"])
    return report
