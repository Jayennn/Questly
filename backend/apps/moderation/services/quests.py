"""Moderating a quest: what deletion would do, the detail, and the deletion.

Quest deletion follows the contract's R-11 correction: the refund is driven by the
hold's current status (`held → refunded`), never by the act of deletion. A
`cancelled` or `expired` quest has already refunded, and refunding again would
create money.
"""

import uuid
from collections.abc import Mapping
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.models import AuditAction
from apps.moderation.models import (
    ModerationAction,
    ModerationActionType,
    Report,
    ReportResolution,
    ReportTargetType,
)
from apps.moderation.params import (
    MAX_DECISION_REASON,
    MIN_REASON_LENGTH,
    text,
    uuid_value,
)
from apps.moderation.services.reports import resolve_for_decision
from apps.notifications.enums import NotificationType
from apps.notifications.services import notify_many
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.users.models import User
from apps.wallet.enums import EscrowStatus
from config.errors import ErrorCode, ServiceError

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
        raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)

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
    reason = text(
        data.get("reason"),
        field="reason",
        minimum=MIN_REASON_LENGTH,
        maximum=MAX_DECISION_REASON,
        # A malformed deletion reason is a bad field, not a bad report: the
        # report this deletion may cite is a separate, optional value.
        code=ErrorCode.VALIDATION_ERROR,
    )
    report_id = data.get("report_id")
    parsed_report = (
        uuid_value(report_id, "report_id", ErrorCode.VALIDATION_ERROR)
        if report_id
        else None
    )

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
        super().__init__(message, 409, code=ErrorCode.QUEST_NOT_DELETABLE)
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
        raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)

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
    # can no longer be decided. Read before the bulk update: the notification is
    # for the applicant, and `.update()` returns a count.
    closed_rows = list(
        QuestApplication.objects.filter(
            quest=quest, status=ApplicationStatus.APPLIED
        ).select_related("adventurer")
    )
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

    # E-56 is an emitter of `quest_cancelled` (§16.2): an applicant whose
    # application was closed by an Admin deletion is told the quest is gone, not
    # that they were rejected. The reason is deliberately absent — a moderation
    # decision is not the applicant's business.
    notify_many(
        recipients=[row.adventurer for row in closed_rows],
        type=NotificationType.QUEST_CANCELLED,
        payload={
            "quest_id": quest.id,
            "quest_title": quest.title,
            "cancelled_by": "admin",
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
