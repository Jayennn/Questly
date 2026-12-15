"""Suspending, banning, and lifting a sanction.

The rule that shapes all of it: **the sanction writes `account_status` and
nothing else.** `verification_status` survives a ban, so the record of an identity
check outlives the account's ability to use it — the mirror image of approval,
which writes `verification_status` and never the sanction.

Two different severities, deliberately not one:

- A **suspension** is reversible and does not rewrite history. Open quests are
  left alone; they simply stop moving. Cancelling them would refund escrow and
  erase the user's standing for a decision an Admin may reverse tomorrow.
- A **ban** is not. The account cannot authenticate at all, so anything it owns
  that other people are waiting on has to be resolved now: open quests are
  cancelled and refunded, live assignments are released, pending applications are
  closed. Leaving them would strand a Quest Giver's escrow and an Adventurer's
  assignment behind an account that can never act again.

Neither touches money that is already the user's. A banned account keeps its
balance and its ledger; it simply cannot authenticate to move it.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.audit.models import AuditAction
from apps.audit.services import record
from apps.moderation.models import ModerationActionType
from apps.notifications.enums import NotificationType
from apps.notifications.services import notify, notify_many
from apps.users.enums import AccountStatus, Role
from apps.users.models import User
from config.errors import ErrorCode, ServiceError

MIN_REASON_LENGTH = 10
MAX_REASON_LENGTH = 500

# The five locked values (contract §3.12). `sanction_period_completed` is the one
# that cannot apply to a ban: a ban has no period to complete.
REASON_CODES = frozenset(
    {
        "appeal_accepted",
        "false_positive",
        "sanction_period_completed",
        "case_resolved",
        "admin_error",
    }
)
SUSPENSION_ONLY_REASON = "sanction_period_completed"


@dataclass(frozen=True)
class SanctionResult:
    user: User
    previous_status: str
    previous_sanctioned_at: datetime | None
    # Quests and assignments the ban had to resolve. Zero for a suspension, which
    # deliberately leaves them alone.
    cancelled_quests: int = 0
    released_assignments: int = 0
    closed_applications: int = 0


def _report_id(data: Mapping[str, Any]) -> uuid.UUID | None:
    """The report a decision names, if it names one.

    Parsed here rather than trusted: a malformed id must not reach the resolver,
    which would answer 404 for a report that was never named.
    """
    raw = data.get("report_id")
    if raw in (None, ""):
        return None
    try:
        return uuid.UUID(str(raw))
    except ValueError as exc:
        raise ServiceError(
            "Sanction invalid",
            400,
            {"report_id": ["must be a UUID"]},
            code=ErrorCode.SANCTION_INVALID,
        ) from exc


def _decision(
    admin: User,
    action: str,
    *,
    target_type: str,
    target_id: uuid.UUID,
    reason: str,
    report_id: uuid.UUID | None = None,
) -> None:
    """Record a sanction as a moderation decision, resolving a named report.

    Separate from the audit entry because it answers a different question: the
    audit log records what happened, this records what was decided about an
    account, and it is what E-58 lists beside the account. A decision naming a
    report also closes that report — the contract's R-12 link, without which a
    forwarded report could never reach a terminal state.
    """
    from apps.moderation.models import ModerationAction, ReportResolution
    from apps.moderation.services import resolve_for_decision

    report = resolve_for_decision(
        admin,
        report_id,
        resolution=(
            ReportResolution.USER_BANNED
            if action == ModerationActionType.USER_BANNED
            else ReportResolution.USER_SUSPENDED
        ),
        target_type=target_type,
        target_id=target_id,
        reason=reason,
    )

    ModerationAction.objects.create(
        admin=admin,
        report=report,
        action=action,
        target_type=target_type,
        target_id=target_id,
        reason=reason,
    )


def _validated_reason(raw: Any) -> str:
    if not isinstance(raw, str):
        raise ServiceError(
            "Sanction invalid",
            400,
            {"reason": ["is required"]},
            code=ErrorCode.SANCTION_INVALID,
        )
    reason = raw.strip()
    if not MIN_REASON_LENGTH <= len(reason) <= MAX_REASON_LENGTH:
        raise ServiceError(
            "Sanction invalid",
            400,
            {
                "reason": [
                    f"must be {MIN_REASON_LENGTH} to {MAX_REASON_LENGTH} characters"
                ]
            },
            code=ErrorCode.SANCTION_INVALID,
        )
    return reason


def _target(admin: User, user_id: uuid.UUID) -> User:
    """The account to sanction, locked.

    An Admin may not sanction themselves: the self-lift guard exists because the
    two decisions are separate, and letting one Admin suspend the only other one
    is a way to lock everybody out.
    """
    user = User.objects.select_for_update().filter(id=user_id).first()
    if user is None:
        raise ServiceError("User not found", 404, code=ErrorCode.USER_NOT_FOUND)
    if user.id == admin.id:
        raise ServiceError(
            "You cannot sanction your own account",
            409,
            code=ErrorCode.SELF_SANCTION_PROHIBITED,
        )
    if user.is_admin or user.is_staff or user.is_superuser:
        raise ServiceError(
            "Administrator accounts are protected from moderation sanctions",
            403,
            code=ErrorCode.ADMIN_SANCTION_PROHIBITED,
        )
    return user


def _flag_active_quests_on_suspend(
    admin: User,
    user: User,
    reason: str,
) -> list[str]:
    """EC-23: Flag active quests for admin review & notify counterparties.

    Escrow is left untouched so funds do not vanish unilaterally, while an open
    moderation report ensures admins review any in-flight work involving a
    suspended participant.
    """
    from apps.moderation.models import (
        Report,
        ReportCategory,
        ReportStatus,
        ReportTargetType,
    )
    from apps.quests.enums import ApplicationStatus, QuestStatus
    from apps.quests.models import Quest, QuestApplication

    active_statuses = (QuestStatus.ACCEPTED, QuestStatus.IN_PROGRESS)
    flagged_ids: list[str] = []

    as_giver = list(Quest.objects.filter(quest_giver=user, status__in=active_statuses))
    as_adventurer = list(
        Quest.objects.filter(
            status__in=active_statuses,
            applications__adventurer=user,
            applications__status=ApplicationStatus.ACCEPTED,
        )
        .select_related("quest_giver")
        .distinct()
    )

    seen: set[uuid.UUID] = set()
    for quest in [*as_giver, *as_adventurer]:
        if quest.id in seen:
            continue
        seen.add(quest.id)
        flagged_ids.append(str(quest.id))

        already_flagged = Report.objects.filter(
            target_type=ReportTargetType.QUEST,
            target_id=quest.id,
            status__in=(ReportStatus.OPEN, ReportStatus.FORWARDED),
        ).exists()
        if not already_flagged:
            Report.objects.create(
                reporter=admin,
                target_type=ReportTargetType.QUEST,
                target_id=quest.id,
                category=ReportCategory.OTHER,
                reason=(
                    f"Automatic review flag: participant @{user.username} was "
                    f"suspended while quest was active ({reason[:120]})."
                )[:1000],
            )

        # Notify the counterparty so they know admin moderation is reviewing.
        if quest.quest_giver.id == user.id:
            accepted = (
                QuestApplication.objects.select_related("adventurer")
                .filter(quest=quest, status=ApplicationStatus.ACCEPTED)
                .first()
            )
            if accepted is not None:
                notify(
                    recipient=accepted.adventurer,
                    type=NotificationType.QUEST_REOPENED,
                    payload={"quest_id": quest.id, "quest_title": quest.title},
                )
        else:
            notify(
                recipient=quest.quest_giver,
                type=NotificationType.QUEST_REOPENED,
                payload={"quest_id": quest.id, "quest_title": quest.title},
            )

    return flagged_ids


def suspend(
    admin: User,
    user_id: uuid.UUID,
    data: Mapping[str, Any],
) -> SanctionResult:
    """E-59: stop an account from transacting, reversibly."""
    reason = _validated_reason(data.get("reason"))
    expires_at = _parsed_expiry(data.get("sanction_expires_at"))

    with transaction.atomic():
        user = _target(admin, user_id)

        if user.account_status == AccountStatus.BANNED:
            raise ServiceError(
                "A banned account cannot be suspended",
                409,
                code=ErrorCode.ACCOUNT_ALREADY_BANNED,
            )

        # Idempotent on an already-suspended account, as the contract requires:
        # a retried request must not fail, and must not lose the earlier reason.
        previous = user.account_status
        previous_at = user.sanctioned_at
        already = user.account_status == AccountStatus.SUSPENDED

        user.account_status = AccountStatus.SUSPENDED
        user.sanctioned_by = admin
        user.sanctioned_at = user.sanctioned_at or timezone.now()
        user.sanction_expires_at = expires_at
        user.save(
            update_fields=[
                "account_status",
                "sanctioned_by",
                "sanctioned_at",
                "sanction_expires_at",
                "updated_at",
            ]
        )

        flagged_quests = _flag_active_quests_on_suspend(admin, user, reason)

        _decision(
            admin,
            ModerationActionType.USER_SUSPENDED,
            target_type="user",
            target_id=user.id,
            reason=reason,
            report_id=_report_id(data),
        )
        record(
            action=AuditAction.USER_SUSPENDED,
            object_type="user",
            object_id=user.id,
            actor=admin,
            metadata={
                "reason": reason,
                "previous_status": previous,
                "sanction_expires_at": (expires_at.isoformat() if expires_at else None),
                "repeated": already,
                "flagged_active_quests": flagged_quests,
            },
        )

        return SanctionResult(
            user=user,
            previous_status=previous,
            previous_sanctioned_at=previous_at,
        )


def ban(admin: User, user_id: uuid.UUID, data: Mapping[str, Any]) -> SanctionResult:
    """E-60: close the account, and resolve everything other people wait on.

    The quest work is the expensive half. It runs in this transaction so a ban
    cannot half-happen — an account marked banned with its quests still open would
    be a quest nobody can progress and nobody can cancel.
    """
    reason = _validated_reason(data.get("reason"))

    with transaction.atomic():
        user = _target(admin, user_id)

        if user.account_status == AccountStatus.BANNED:
            raise ServiceError(
                "This account is already banned",
                409,
                code=ErrorCode.ACCOUNT_ALREADY_BANNED,
            )

        previous = user.account_status
        previous_at = user.sanctioned_at

        user.account_status = AccountStatus.BANNED
        user.sanctioned_by = admin
        user.sanctioned_at = timezone.now()
        # A ban never expires on its own; only a lift ends it.
        user.sanction_expires_at = None
        user.save(
            update_fields=[
                "account_status",
                "sanctioned_by",
                "sanctioned_at",
                "sanction_expires_at",
                "updated_at",
            ]
        )

        resolved = _resolve_ban_side_effects(user, timezone.now())

        _decision(
            admin,
            ModerationActionType.USER_BANNED,
            target_type="user",
            target_id=user.id,
            reason=reason,
            report_id=_report_id(data),
        )
        record(
            action=AuditAction.USER_BANNED,
            object_type="user",
            object_id=user.id,
            actor=admin,
            metadata={
                "reason": reason,
                "previous_status": previous,
                "cancelled_quests": resolved["cancelled_quests"],
                "released_assignments": resolved["released_assignments"],
                "closed_applications": resolved["closed_applications"],
            },
        )

        return SanctionResult(
            user=user,
            previous_status=previous,
            previous_sanctioned_at=previous_at,
            **resolved,
        )


def lift(
    admin: User,
    user_id: uuid.UUID,
    data: Mapping[str, Any],
) -> SanctionResult:
    """E-64: restore operating access.

    `verification_status` is untouched. A lift restores `account_status` only; an
    account that was never verified still cannot transact, which is why the
    request must carry `confirm_verified` — the Admin is asked to acknowledge
    that a lift is not a verification.
    """
    reason = _validated_reason(data.get("reason"))

    if data.get("confirm_verified") is not True:
        raise ServiceError(
            "Sanction invalid",
            400,
            {
                "confirm_verified": [
                    "must be true: a lift restores account_status only, and does "
                    "not verify the account"
                ]
            },
            code=ErrorCode.SANCTION_INVALID,
        )

    reason_code = str(data.get("sanction_reason_code") or "").strip()
    if reason_code not in REASON_CODES:
        raise ServiceError(
            "Sanction invalid",
            400,
            {"sanction_reason_code": [f"must be one of {sorted(REASON_CODES)}"]},
            code=ErrorCode.SANCTION_INVALID,
        )

    with transaction.atomic():
        user = _target(admin, user_id)

        if user.account_status == AccountStatus.ACTIVE:
            raise ServiceError(
                "This account is not sanctioned",
                409,
                code=ErrorCode.ACCOUNT_NOT_SANCTIONED,
            )

        if (
            reason_code == SUSPENSION_ONLY_REASON
            and user.account_status == AccountStatus.BANNED
        ):
            # 422 rather than 400: the request is well-formed, the code simply
            # cannot describe this sanction. A ban has no period to complete.
            raise ServiceError(
                "sanction_period_completed cannot apply to a ban",
                422,
                code=ErrorCode.SANCTION_PERIOD_COMPLETED_INVALID,
            )

        # Raw column: pyright's django-stubs does not model `<fk>_id`.
        sanctioned_by = user.sanctioned_by_id  # type: ignore[attr-defined]
        if (
            sanctioned_by == admin.id
            and admin.id == user.id
            and not _is_only_active_admin(admin)
        ):
            # Unreachable today — `_target` refuses self-sanction — but kept as
            # the guard's home so a future path that allows it cannot skip it.
            raise ServiceError(
                "You imposed this sanction and are not the only active admin",
                403,
                code=ErrorCode.SANCTION_SELF_LIFT_PROHIBITED,
            )

        previous = user.account_status
        previous_at = user.sanctioned_at

        user.account_status = AccountStatus.ACTIVE
        user.sanctioned_by = None
        user.sanctioned_at = None
        user.sanction_expires_at = None
        user.save(
            update_fields=[
                "account_status",
                "sanctioned_by",
                "sanctioned_at",
                "sanction_expires_at",
                "updated_at",
            ]
        )

        _decision(
            admin,
            ModerationActionType.SANCTION_LIFTED,
            target_type="user",
            target_id=user.id,
            reason=reason,
        )
        record(
            action=AuditAction.SANCTION_LIFTED,
            object_type="user",
            object_id=user.id,
            actor=admin,
            metadata={
                "reason": reason,
                "reason_code": reason_code,
                "previous_status": previous,
                "verification_status": user.verification_status,
            },
        )

        # Spec §4.5 item 3: restoring access is a separate decision and the
        # account holder must learn it happened. `account_status` is read after
        # the save, so the payload cannot describe a state that was not written.
        notify(
            recipient=user,
            type=NotificationType.SANCTION_LIFTED,
            payload={
                "account_status": user.account_status,
                "reason_code": reason_code,
            },
        )

        return SanctionResult(
            user=user,
            previous_status=previous,
            previous_sanctioned_at=previous_at,
        )


def expire_suspensions(now: datetime | None = None) -> list[User]:
    """Restore suspended accounts whose period has run out.

    A ban is never selected, because `sanction_expires_at` is always null for one.
    That is the whole difference between the two statuses expressed as a query.
    """
    moment = now or timezone.now()
    due = list(
        User.objects.filter(
            account_status=AccountStatus.SUSPENDED,
            sanction_expires_at__lte=moment,
        ).values_list("id", flat=True)
    )

    restored: list[User] = []
    for user_id in due:
        with transaction.atomic():
            user = User.objects.select_for_update().filter(id=user_id).first()
            # Re-read under the lock: an Admin may have lifted it, or banned the
            # account, since the id list was taken.
            if user is None or user.account_status != AccountStatus.SUSPENDED:
                continue
            if user.sanction_expires_at is None or user.sanction_expires_at > moment:
                continue

            user.account_status = AccountStatus.ACTIVE
            user.sanctioned_by = None
            user.sanctioned_at = None
            user.sanction_expires_at = None
            user.save(
                update_fields=[
                    "account_status",
                    "sanctioned_by",
                    "sanctioned_at",
                    "sanction_expires_at",
                    "updated_at",
                ]
            )

            record(
                action=AuditAction.SANCTION_LIFTED,
                object_type="user",
                object_id=user.id,
                actor_label="system",
                metadata={
                    "reason_code": SUSPENSION_ONLY_REASON,
                    "previous_status": AccountStatus.SUSPENDED,
                },
            )
            # The sanction-expiry worker (§19) sends the same notification an
            # Admin lift does, with the code that says which happened.
            notify(
                recipient=user,
                type=NotificationType.SANCTION_LIFTED,
                payload={
                    "account_status": user.account_status,
                    "reason_code": SUSPENSION_ONLY_REASON,
                },
            )
            restored.append(user)

    return restored


def _parsed_expiry(raw: Any) -> datetime | None:
    if raw in (None, ""):
        return None
    from django.utils.dateparse import parse_datetime

    parsed = parse_datetime(str(raw))
    if parsed is None:
        raise ServiceError(
            "Sanction invalid",
            400,
            {"sanction_expires_at": ["must be an ISO 8601 date-time"]},
            code=ErrorCode.SANCTION_INVALID,
        )
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    if parsed <= timezone.now():
        raise ServiceError(
            "Sanction invalid",
            400,
            {"sanction_expires_at": ["must be in the future"]},
            code=ErrorCode.SANCTION_INVALID,
        )
    return parsed


def _is_only_active_admin(admin: User) -> bool:
    return (
        User.objects.filter(
            role=Role.ADMIN,
            account_status=AccountStatus.ACTIVE,
        ).count()
        <= 1
    )


def _resolve_ban_side_effects(user: User, now: datetime) -> dict[str, int]:
    """Close everything the banned account still owes somebody.

    Imported here rather than at module level: `quests` imports this app's models,
    so a top-level import in both directions is a cycle.
    """
    from apps.quests.enums import ApplicationStatus, QuestStatus
    from apps.quests.models import Quest, QuestApplication
    from apps.quests.services.lifecycle import close_assignment
    from apps.wallet.services import escrow

    cancelled = 0
    released = 0
    closed = 0

    # 1. Quests this user owns that nobody has been accepted for. Cancelled with a
    #    full refund: the work can no longer be offered by this account.
    owned = Quest.objects.select_for_update().filter(
        quest_giver=user,
        status__in=(QuestStatus.OPEN, QuestStatus.APPLIED),
    )
    for quest in owned:
        # Read before the bulk update: the applicants are who the notification
        # is for, and `.update()` returns a count.
        closed_rows = list(
            QuestApplication.objects.filter(
                quest=quest,
                status__in=(ApplicationStatus.APPLIED, ApplicationStatus.ACCEPTED),
            ).select_related("adventurer")
        )
        QuestApplication.objects.filter(
            quest=quest,
            status__in=(ApplicationStatus.APPLIED, ApplicationStatus.ACCEPTED),
        ).update(status=ApplicationStatus.CANCELLED_BY_ADMIN, decided_at=now)
        escrow.refund_escrow(quest, user)
        quest.status = QuestStatus.CANCELLED
        quest.cancelled_at = now
        quest.cancellation_reason = "Account banned"
        quest.save(
            update_fields=[
                "status",
                "cancelled_at",
                "cancellation_reason",
                "updated_at",
            ]
        )
        # E-60 closes the quest, so every applicant is told it was cancelled —
        # by an Admin, which is what `cancelled_by` distinguishes (§16.2).
        notify_many(
            recipients=[row.adventurer for row in closed_rows],
            type=NotificationType.QUEST_CANCELLED,
            payload={
                "quest_id": quest.id,
                "quest_title": quest.title,
                "cancelled_by": "admin",
            },
        )
        cancelled += 1

    # 2. Assignments this user holds as the Adventurer. Released through the same
    #    transition a timeout uses, so the quest reopens or expires by its
    #    deadline. The application is `cancelled_by_admin`, not `withdrawn` or
    #    `timed_out`, so the completion rate does not count it: the Adventurer did
    #    not choose to leave, and a sanction is not a failure to deliver.
    held = QuestApplication.objects.select_related("quest").filter(
        adventurer=user, status=ApplicationStatus.ACCEPTED
    )
    for application in held:
        close_assignment(
            application.quest,
            application,
            now,
            status=ApplicationStatus.CANCELLED_BY_ADMIN,
        )
        released += 1

    # 3. Undecided applications on other people's quests. Closed so the applicant
    #    never occupies a slot a Quest Giver could accept.
    closed = QuestApplication.objects.filter(
        adventurer=user, status=ApplicationStatus.APPLIED
    ).update(status=ApplicationStatus.CANCELLED_BY_ADMIN, decided_at=now)

    return {
        "cancelled_quests": cancelled,
        "released_assignments": released,
        "closed_applications": closed,
    }
