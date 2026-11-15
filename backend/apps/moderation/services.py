"""Reports, and the Admin decisions that resolve them.

Two rules shape this module:

1. **A report may only name something the reporter can see.** Otherwise the form
   is an existence oracle: POST a UUID, learn from the 404 whether it is real.
2. **A decision resolves a report only when the decision names it.** An Admin may
   act on their own observation — that decision resolves no report — and a report
   that names a decision it did not produce would make the audit trail claim
   something nobody decided.

Quest deletion follows the contract's R-11 correction: the refund is driven by the
hold's current status (`held → refunded`), never by the act of deletion. A
`cancelled` or `expired` quest has already refunded, and refunding again would
create money.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.db.models import Count, Max, QuerySet
from django.utils import timezone
from django.utils.dateparse import parse_datetime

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
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.users.enums import AccountStatus
from apps.users.models import User
from apps.wallet.enums import EscrowStatus
from config.errors import ServiceError

MIN_REASON_LENGTH = 10
MAX_REPORT_REASON = 1000
MAX_DECISION_REASON = 500
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

# The statuses a quest may be deleted in (E-56's allowlist). Everything from
# `accepted` upward is refused: deleting it would destroy money owed for work
# performed, or hand the Adventurer a loss with no adjudication path.
DELETABLE_STATUSES = frozenset(
    {
        QuestStatus.OPEN,
        QuestStatus.APPLIED,
        QuestStatus.CANCELLED,
        QuestStatus.EXPIRED,
    }
)


# --------------------------------------------------------------------- reports


@dataclass(frozen=True)
class ReportPage:
    count: int
    page: int
    page_size: int
    results: list[Report]


def _text(raw: Any, *, field: str, minimum: int, maximum: int) -> str:
    if not isinstance(raw, str):
        raise ServiceError("Report invalid", 400, {field: ["is required"]})
    cleaned = raw.strip()
    if not minimum <= len(cleaned) <= maximum:
        raise ServiceError(
            "Report invalid",
            400,
            {field: [f"must be {minimum} to {maximum} characters"]},
        )
    return cleaned


def _uuid(raw: Any, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(raw))
    except (TypeError, ValueError) as exc:
        raise ServiceError("Report invalid", 400, {field: ["must be a UUID"]}) from exc


def _choice(raw: Any, allowed: Any, field: str) -> str:
    if not isinstance(raw, str) or raw not in allowed:
        raise ServiceError(
            "Report invalid",
            400,
            {field: [f"must be one of {sorted(allowed)}"]},
        )
    return raw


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
            raise ServiceError("Target not found", 404)

        is_owner = quest.quest_giver.id == reporter.id
        is_participant = QuestApplication.objects.filter(
            quest=quest, adventurer=reporter
        ).exists()
        if not (is_owner or is_participant or quest.status == QuestStatus.OPEN):
            raise ServiceError("Target not found", 404)
        return

    if target_type == ReportTargetType.USER:
        if not User.objects.filter(id=target_id).exists():
            raise ServiceError("Target not found", 404)
        return

    # `message` is a legal enum value with nothing behind it: chat does not exist
    # in this build. Refusing with the same 404 as a missing target keeps the
    # answer honest — there is no message to report — and keeps the enum
    # accepted rather than rejecting a value the contract defines.
    raise ServiceError("Target not found", 404)


def create_report(reporter: User, data: Mapping[str, Any]) -> Report:
    """E-41: file a complaint.

    No notification to the reported party, and no audit entry: informing a suspect
    would defeat the purpose, and the audit trail starts when an Admin acts.
    """
    target_type = _choice(
        data.get("target_type"), ReportTargetType.values, "target_type"
    )
    target_id = _uuid(data.get("target_id"), "target_id")
    category = _choice(data.get("category"), ReportCategory.values, "category")
    reason = _text(
        data.get("reason"),
        field="reason",
        minimum=MIN_REASON_LENGTH,
        maximum=MAX_REPORT_REASON,
    )

    if target_type == ReportTargetType.USER and target_id == reporter.id:
        raise ServiceError("You cannot report yourself", 403)

    _target_visible_to(reporter, target_type, target_id)

    existing = Report.objects.filter(
        reporter=reporter,
        target_type=target_type,
        target_id=target_id,
        status__in=(ReportStatus.OPEN, ReportStatus.FORWARDED),
    ).exists()
    if existing:
        raise ServiceError(
            "You have already reported this and it is still being reviewed", 409
        )

    return Report.objects.create(
        reporter=reporter,
        target_type=target_type,
        target_id=target_id,
        category=category,
        reason=reason,
    )


def _page(params: Mapping[str, Any], queryset: QuerySet) -> tuple[int, int, int]:
    page = _positive(params.get("page"), 1)
    page_size = min(
        _positive(params.get("page_size"), DEFAULT_PAGE_SIZE), MAX_PAGE_SIZE
    )
    return page, page_size, queryset.count()


def _positive(raw: Any, default: int) -> int:
    if raw in (None, ""):
        return default
    try:
        value = int(str(raw))
    except (TypeError, ValueError) as exc:
        raise ServiceError(
            "Invalid pagination", 400, {"page": ["must be an integer"]}
        ) from exc
    if value < 1:
        raise ServiceError("Invalid pagination", 400, {"page": ["must be at least 1"]})
    return value


def _status_list(params: Mapping[str, Any], default: str) -> list[str]:
    raw = params.get("status")
    if raw in (None, ""):
        return [default]
    values = [part.strip() for part in str(raw).split(",") if part.strip()]
    unknown = [value for value in values if value not in ReportStatus.values]
    if unknown:
        raise ServiceError(
            "Unknown status", 400, {"status": [f"unknown: {', '.join(unknown)}"]}
        )
    return values


def list_reports(params: Mapping[str, Any]) -> ReportPage:
    """E-42: the report queue, with per-status counts for the dashboard tabs."""
    queryset = Report.objects.select_related("reporter")

    statuses = _status_list(params, ReportStatus.OPEN)
    queryset = queryset.filter(status__in=statuses)

    category = params.get("category")
    if category not in (None, ""):
        _choice(category, ReportCategory.values, "category")
        queryset = queryset.filter(category=category)

    target_type = params.get("target_type")
    if target_type not in (None, ""):
        _choice(target_type, ReportTargetType.values, "target_type")
        queryset = queryset.filter(target_type=target_type)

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
        raise ServiceError("Report not found", 404)
    return report


def _locked_report(report_id: uuid.UUID) -> Report:
    report = Report.objects.select_for_update().filter(id=report_id).first()
    if report is None:
        raise ServiceError("Report not found", 404)
    if report.status in (ReportStatus.RESOLVED, ReportStatus.REJECTED):
        raise ServiceError("That report has already been handled", 409)
    return report


def forward(admin: User, report_id: uuid.UUID, data: Mapping[str, Any]) -> Report:
    """E-44: send a report to the flow that can decide it."""
    destination = _choice(
        data.get("destination"),
        {"quest_moderation", "user_moderation"},
        "destination",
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
                "That destination does not match this report's target", 409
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
    cleaned = _text(
        reason, field="reason", minimum=MIN_REASON_LENGTH, maximum=MAX_DECISION_REASON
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
        raise ServiceError("That report is about a different object", 409)

    report.status = ReportStatus.RESOLVED
    report.resolution = resolution
    report.resolved_by = admin
    report.resolved_at = timezone.now()
    report.save(update_fields=["status", "resolution", "resolved_by", "resolved_at"])
    return report


# ------------------------------------------------------------------- quest reads


def _report_rows(target_type: str, target_ids: list[uuid.UUID]) -> dict:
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


def _sorted_reported(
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

    statuses = _status_list(params, ReportStatus.OPEN)
    # The default is the two live statuses together, which is why this read
    # differs from `list_reports`: a moderation queue shows everything not yet
    # decided, not only the untriaged.
    if params.get("status") in (None, ""):
        statuses = [ReportStatus.OPEN, ReportStatus.FORWARDED]
    queryset = queryset.filter(status__in=statuses)

    category = params.get("category")
    if category not in (None, ""):
        _choice(category, ReportCategory.values, "category")
        queryset = queryset.filter(category=category)

    _range(params, queryset, "created_at")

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
        )

    page = _positive(params.get("page"), 1)
    page_size = min(
        _positive(params.get("page_size"), DEFAULT_PAGE_SIZE), MAX_PAGE_SIZE
    )
    window = rows[(page - 1) * page_size : page * page_size]
    return [row["target_id"] for row in window], page, page_size, len(rows)


def _range(params: Mapping[str, Any], queryset: QuerySet, field: str) -> None:
    """Apply the inclusive date bounds, refusing a malformed one."""
    for key, lookup in (
        ("created_from", f"{field}__gte"),
        ("created_to", f"{field}__lte"),
    ):
        raw = params.get(key)
        if raw in (None, ""):
            continue
        parsed = parse_datetime(str(raw))
        if parsed is None:
            raise ServiceError(
                "Invalid date", 400, {key: ["must be an ISO 8601 date-time"]}
            )
        if timezone.is_naive(parsed):
            parsed = timezone.make_aware(parsed)
        queryset = queryset.filter(**{lookup: parsed})


def deletion_effect(quest: Quest) -> tuple[bool, str]:
    """Whether this quest may be deleted, and what deleting it would do.

    Computed from the escrow state, not from the coordinates or the status alone:
    the contract's R-11 correction is that the money movement is driven by
    `held → refunded`, so a `cancelled` quest is deletable and moves nothing.
    """
    if quest.status not in DELETABLE_STATUSES:
        return False, "refused"

    hold = getattr(quest, "escrow_hold", None)
    if hold is None:
        return True, "no_escrow_movement"
    if hold.status == EscrowStatus.HELD:
        return True, "full_refund"
    return True, "no_escrow_movement"


def list_reported_quests(params: Mapping[str, Any]) -> dict[str, Any]:
    """E-54: the moderation queue, grouped by quest."""
    # Live quests only, restricted before paging: a deleted quest has been dealt
    # with, and counting it would make the total promise rows the page cannot show.
    ids, page, page_size, total = _sorted_reported(
        ReportTargetType.QUEST,
        params,
        eligible=Quest.objects.values_list("id", flat=True),
    )

    quests = Quest.objects.select_related("quest_giver").in_bulk(ids)
    reports = _report_rows(ReportTargetType.QUEST, ids)

    results = []
    for quest_id in ids:
        quest = quests.get(quest_id)
        if quest is None:
            # Unreachable through the API — deletion is soft — but the reports
            # outlive their target by design, so a row deleted from the shell is
            # skipped rather than crashing the queue.
            continue
        entry = reports[quest_id]
        latest = entry["latest"]
        results.append(
            {
                "quest": {
                    "id": str(quest.id),
                    "title": quest.title,
                    "status": quest.status,
                    "payment_amount": quest.payment_amount,
                    "created_at": quest.created_at.isoformat(),
                },
                "report_count": entry["count"],
                "latest_report": (
                    {
                        "id": str(latest.id),
                        "category": latest.category,
                        "created_at": latest.created_at.isoformat(),
                    }
                    if latest is not None
                    else None
                ),
                "quest_giver": {
                    "id": str(quest.quest_giver.id),
                    "username": quest.quest_giver.username,
                    "account_status": quest.quest_giver.account_status,
                },
            }
        )

    return {
        "count": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
        "results": results,
    }


def read_quest_for_moderation(quest_id: uuid.UUID) -> dict[str, Any]:
    """E-55: everything an Admin needs to judge a quest, and no precise point.

    The location is the same fuzzy block any authenticated viewer receives. An
    Admin never gets the true coordinate on any path: moderation needs to know
    where a quest is in the aggregate, not to stand at the door.
    """
    # `all_objects`: a report outlives the quest it is about, so an Admin must be
    # able to open a quest that has already been deleted and see why.
    quest = Quest.all_objects.select_related("quest_giver").filter(id=quest_id).first()
    if quest is None:
        raise ServiceError("Quest not found", 404)

    from apps.quests.geo import FUZZY_RADIUS_M, fuzzy_center

    center_lat, center_lng = fuzzy_center(quest.latitude, quest.longitude)
    hold = getattr(quest, "escrow_hold", None)
    deletable, effect = deletion_effect(quest)

    adventurer = (
        QuestApplication.objects.filter(quest=quest, status=ApplicationStatus.ACCEPTED)
        .select_related("adventurer")
        .first()
    )

    reports = list(
        Report.objects.filter(target_type=ReportTargetType.QUEST, target_id=quest.id)
    )

    return {
        "quest": {
            "id": str(quest.id),
            "title": quest.title,
            "description": quest.description,
            "status": quest.status,
            "payment_amount": quest.payment_amount,
            "expires_at": quest.expires_at.isoformat(),
            "deleted_at": (quest.deleted_at.isoformat() if quest.deleted_at else None),
        },
        "quest_giver": {
            "id": str(quest.quest_giver.id),
            "username": quest.quest_giver.username,
            "account_status": quest.quest_giver.account_status,
            "verification_status": quest.quest_giver.verification_status,
            "trust_score": str(quest.quest_giver.trust_score),
        },
        "adventurer": (
            {
                "id": str(adventurer.adventurer.id),
                "username": adventurer.adventurer.username,
                "account_status": adventurer.adventurer.account_status,
            }
            if adventurer is not None
            else None
        ),
        "location": {
            "precision": "fuzzy",
            "center": {
                "latitude": str(center_lat),
                "longitude": str(center_lng),
            },
            "radius_m": FUZZY_RADIUS_M,
            "label": None,
        },
        "location_precision_note": (
            "Precise coordinates are available only to the Quest Giver and the "
            "current Adventurer, and are deleted once the quest is paid, "
            "cancelled, or expired."
        ),
        "escrow": {
            "status": hold.status if hold is not None else "none",
            "amount": str(hold.amount) if hold is not None else None,
            "released_at": (
                hold.released_at.isoformat()
                if hold is not None and hold.released_at
                else None
            ),
        },
        "reports": [
            {
                "id": str(report.id),
                "category": report.category,
                "status": report.status,
                "created_at": report.created_at.isoformat(),
            }
            for report in reports
        ],
        "deletable": deletable,
        "deletion_effect": effect,
    }


def delete_quest(
    admin: User,
    quest_id: uuid.UUID,
    data: Mapping[str, Any],
) -> dict[str, Any]:
    """E-56: soft-delete a violating quest, refunding only if it still holds funds.

    The refund is conditional on the hold's status inside the transaction. An
    earlier draft of the contract refunded on deletion, which would create money
    for a quest that had already expired and been refunded (R-11).
    """
    reason = _text(
        data.get("reason"),
        field="reason",
        minimum=MIN_REASON_LENGTH,
        maximum=MAX_DECISION_REASON,
    )
    report_id = data.get("report_id")
    parsed_report = _uuid(report_id, "report_id") if report_id else None

    from apps.wallet.services import escrow

    try:
        with transaction.atomic():
            return _delete_quest_locked(admin, quest_id, reason, parsed_report, escrow)
    except _DeleteRefused as exc:
        # Recorded outside the transaction, because the row written inside the
        # block that raised would be rolled back with it — leaving a refusal
        # nobody can see, which looks exactly like a button that did nothing.
        audit.record(
            action=AuditAction.QUEST_DELETE_REFUSED,
            object_type="quest",
            object_id=quest_id,
            actor=admin,
            metadata={"status": exc.status, "reason": reason},
        )
        raise


class _DeleteRefused(ServiceError):
    """The quest is in a state deletion refuses, carrying that state.

    A subclass rather than a flag so the caller can tell this refusal from every
    other one — a report mismatch or a bad reason must not be audited as a
    deletion refusal.
    """

    def __init__(self, message: str, status: str) -> None:
        super().__init__(message, 409)
        self.status = status


def _delete_quest_locked(
    admin: User,
    quest_id: uuid.UUID,
    reason: str,
    parsed_report: uuid.UUID | None,
    escrow: Any,
) -> dict[str, Any]:
    """The body of the deletion, inside the caller's transaction."""
    # `all_objects`: a repeat call must find the row it already deleted and
    # replay the outcome, rather than answering 404 as though the quest never
    # existed.
    quest = (
        Quest.all_objects.select_for_update()
        .select_related("quest_giver")
        .filter(id=quest_id)
        .first()
    )
    if quest is None:
        raise ServiceError("Quest not found", 404)

    if quest.deleted_at is not None:
        # A repeat call is not an error: an Admin who double-clicks a
        # destructive button must not see a failure, and must never cause a
        # second refund.
        return {
            "quest": {
                "id": str(quest.id),
                "deleted": True,
                "deleted_at": quest.deleted_at.isoformat(),
            },
            "escrow": {"status": "unchanged", "amount": None},
            "refunded_to": None,
            "report": None,
            "idempotent_replay": True,
        }

    if quest.status not in DELETABLE_STATUSES:
        # The refusal is itself a decision worth recording: SD-015 shows the
        # Admin being told no. `_DeleteRefused` carries the status so the
        # caller can audit it after the rollback.
        raise _DeleteRefused(
            "A quest with an accepted adventurer cannot be deleted",
            quest.status,
        )

    report = resolve_for_decision(
        admin,
        parsed_report,
        resolution=ReportResolution.QUEST_DELETED,
        target_type=ReportTargetType.QUEST,
        target_id=quest.id,
        reason=reason,
    )

    hold = getattr(quest, "escrow_hold", None)
    refunded: dict[str, Any] | None = None
    escrow_block: dict[str, Any] = {"status": "none", "amount": None}

    if hold is not None:
        # Whether *this call* moved money, not whether the hold ends up
        # refunded: a `cancelled` quest is already refunded, and reporting a
        # refund there would claim a movement that never happened.
        was_held = hold.status == EscrowStatus.HELD
        # `refund_escrow` is itself conditional on `held`, so this is the
        # single place that decides whether money moves.
        escrow.refund_escrow(quest, quest.quest_giver)
        hold.refresh_from_db()
        escrow_block = {
            "status": hold.status,
            "amount": str(hold.amount),
        }
        if was_held and hold.status == EscrowStatus.REFUNDED:
            refunded = {
                "user_id": str(quest.quest_giver.id),
                "amount": str(hold.amount),
            }

    # Undecided applications are closed, so no applicant waits on a quest that
    # can no longer be decided.
    QuestApplication.objects.filter(
        quest=quest, status=ApplicationStatus.APPLIED
    ).update(status=ApplicationStatus.CANCELLED_BY_ADMIN, decided_at=timezone.now())

    quest.deleted_at = timezone.now()
    quest.deleted_by = admin
    quest.deletion_reason = reason[:500]
    quest.save(
        update_fields=[
            "deleted_at",
            "deleted_by",
            "deletion_reason",
            "updated_at",
        ]
    )

    ModerationAction.objects.create(
        admin=admin,
        report=report,
        action=ModerationActionType.QUEST_DELETED,
        target_type=ReportTargetType.QUEST,
        target_id=quest.id,
        reason=reason,
    )
    audit.record(
        action=AuditAction.QUEST_DELETED,
        object_type="quest",
        object_id=quest.id,
        actor=admin,
        metadata={
            "reason": reason,
            "status_before": quest.status,
            "report_id": str(report.id) if report is not None else None,
        },
    )

    return {
        "quest": {
            "id": str(quest.id),
            "deleted": True,
            "deleted_at": quest.deleted_at.isoformat(),
        },
        "escrow": escrow_block,
        "refunded_to": refunded,
        "report": (
            {
                "id": str(report.id),
                "status": report.status,
                "resolution": report.resolution,
            }
            if report is not None
            else None
        ),
        "idempotent_replay": False,
    }


# -------------------------------------------------------------------- user reads


def list_reported_users(params: Mapping[str, Any]) -> dict[str, Any]:
    """E-57: accounts with reports against them, grouped by account."""
    account_status = params.get("account_status")
    eligible: QuerySet | None = None
    if account_status not in (None, ""):
        _choice(account_status, AccountStatus.values, "account_status")
        # Restricted before paging, so the total matches what the filter selects.
        eligible = User.objects.filter(account_status=str(account_status)).values("id")

    ids, page, page_size, total = _sorted_reported(
        ReportTargetType.USER, params, eligible=eligible
    )

    users = User.objects.in_bulk(ids)
    reports = _report_rows(ReportTargetType.USER, ids)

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


def read_user_for_moderation(user_id: uuid.UUID) -> dict[str, Any]:
    """E-58: one account, as an Admin judging a report against it sees it.

    `email` and `phone_number` are present because moderation requires
    identifying a person; nothing here is searchable by those values, and the
    wallet block is two derived totals so an Admin can see that a refund exists —
    not so balances can be browsed.
    """
    user = User.objects.filter(id=user_id).first()
    if user is None:
        raise ServiceError("User not found", 404)

    from apps.gamification.services import compute_trust, inputs_for
    from apps.wallet.services.escrow import held_balance
    from apps.wallet.services.ledger import account_for, balance_for

    inputs = inputs_for(user)
    trust = compute_trust(inputs)
    balance = balance_for(account_for(user))

    reports = list(
        Report.objects.filter(target_type=ReportTargetType.USER, target_id=user.id)
    )
    actions = list(
        ModerationAction.objects.filter(
            target_type=ReportTargetType.USER, target_id=user.id
        )
    )

    recent = list(Quest.objects.filter(quest_giver=user).order_by("-created_at")[:5])

    return {
        "user": {
            "id": str(user.id),
            "username": user.username,
            "email": user.email,
            "phone_number": user.phone_number,
            "account_status": user.account_status,
            "verification_status": user.verification_status,
            "created_at": user.created_at.isoformat(),
        },
        "gamification": {
            "level": user.level,
            "xp": user.experience,
            "trust_score": str(user.trust_score),
            "completion_rate": str(trust.completion_rate),
            "completed_quests": inputs.completed_paid,
            "cancelled_after_approval": inputs.cancelled_after_approval,
        },
        "activity": {
            "quests_created": Quest.objects.filter(quest_giver=user).count(),
            "quests_completed_as_adventurer": inputs.completed_paid,
            "reports_received": len(reports),
            "reports_submitted": Report.objects.filter(reporter=user).count(),
            "moderation_actions": [
                {
                    "action": action.action,
                    "reason": action.reason,
                    "created_at": action.created_at.isoformat(),
                }
                for action in actions
            ],
        },
        "reports": [
            {
                "id": str(report.id),
                "category": report.category,
                "status": report.status,
                "created_at": report.created_at.isoformat(),
            }
            for report in reports
        ],
        "wallet": {
            "available_balance": str(balance.available),
            "held_balance": str(held_balance(user)),
        },
        "recent_quests": [
            {
                "id": str(quest.id),
                "title": quest.title,
                "status": quest.status,
                "created_at": quest.created_at.isoformat(),
            }
            for quest in recent
        ],
    }
