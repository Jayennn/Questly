"""The rest of the quest lifecycle: start, complete, confirm, cancel.

Each transition locks the quest row and re-reads its status, so two requests
cannot both advance the same quest — the same rule the decision endpoints use.

The product's terminal states are `paid` and `cancelled`, and both are reached
here. Escrow does not exist yet, so `paid` currently means "the Quest Giver
accepted the work" rather than "funds were released"; the ledger will attach to
this transition without changing it.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.models import AuditAction
from apps.chat.assignments import close_chat
from apps.notifications.enums import NotificationType
from apps.notifications.services import notify, notify_many
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.quests.policy import auto_release_enabled, auto_release_window
from apps.users.models import User
from apps.wallet.services import escrow
from config.errors import ErrorCode, ServiceError

logger = logging.getLogger(__name__)

MAX_CANCELLATION_REASON = 300


@dataclass(frozen=True)
class LifecycleResult:
    quest: Quest
    # Applications closed by the transition, where the transition closes any.
    closed_applications: int = 0
    # The assignment the transition acted on, where one is the subject — E-30
    # reports the application's new status, so the caller must not re-read it.
    application: QuestApplication | None = None
    # Present on the transition that pays out: the escrow split and the
    # Adventurer's numbers after the XP award. `Any` for both because importing
    # their types here would be a cycle — `gamification` reads quests, and
    # `wallet.escrow` already imports this app's models.
    payout: Any = None
    gamification: Any = None


def start_window_closes_at(quest: Quest) -> datetime:
    """When the Adventurer's chance to start this quest runs out.

    `start_by` plus the configured grace period. One function because three
    callers must agree on it: the start endpoint, the timeout sweep that owns the
    transition once it closes, and the deadline sweep that must *not* take the
    row first. Two of those computing it separately is how a quest gets expired
    and timed out in the same minute.
    """
    return quest.start_by + timedelta(hours=settings.ASSIGNMENT_START_GRACE_HOURS)


def start_work(adventurer: User, quest_id: uuid.UUID) -> LifecycleResult:
    """Move an accepted quest to `in_progress`.

    The start window is `start_by + ASSIGNMENT_START_GRACE_HOURS`: a Quest Giver
    who says "start by 6pm" means 6pm plus a grace period, not 6pm exactly, and
    the worker applies the same window when it times an assignment out.
    """
    with transaction.atomic():
        quest = _locked(quest_id)

        application = _assignment(quest, adventurer)
        if application is None:
            # 404, not 403: a caller who is not the assigned Adventurer has no
            # relationship to this quest, and confirming one would disclose the
            # assignment to a previous applicant.
            raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)

        if quest.status != QuestStatus.ACCEPTED:
            raise ServiceError(
                "This quest is not waiting to be started",
                409,
                code=ErrorCode.QUEST_NOT_AWAITING_START,
            )

        if timezone.now() > start_window_closes_at(quest):
            raise ServiceError(
                "The start window for this quest has closed",
                409,
                code=ErrorCode.START_WINDOW_CLOSED,
            )

        quest.status = QuestStatus.IN_PROGRESS
        quest.started_at = timezone.now()
        quest.save(update_fields=["status", "started_at", "updated_at"])

        return LifecycleResult(quest=quest)


def complete_work(adventurer: User, quest_id: uuid.UUID) -> LifecycleResult:
    """Move an in-progress quest to `completed`, backed by its evidence.

    **A quest cannot be completed with no evidence on it.** That is the contract's
    E-34/E-35 pair: the Adventurer uploads photos of the finished work, and
    completion is the assertion that those photos are it. Without the check this
    function would be the Adventurer's word again, and the Quest Giver would be
    asked to release escrow against nothing.

    Evidence is not *judged* here — that is the Quest Giver's decision, made by
    confirming. What this guards is that there is something to judge.
    """
    with transaction.atomic():
        quest = _locked(quest_id)

        application = _assignment(quest, adventurer)
        if application is None:
            raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)

        if quest.status != QuestStatus.IN_PROGRESS:
            raise ServiceError(
                "This quest is not in progress",
                409,
                code=ErrorCode.QUEST_NOT_IN_PROGRESS,
            )

        # Imported here rather than at module scope: `evidence` reads this module's
        # models and its own service, and a top-level import would close the cycle
        # through `apps.quests.services`.
        from apps.quests.services.evidence import has_evidence

        if not has_evidence(quest):
            raise ServiceError(
                "Attach at least one photo of the finished work before completing",
                409,
                code=ErrorCode.EVIDENCE_REQUIRED,
            )

        now = timezone.now()
        quest.status = QuestStatus.COMPLETED
        quest.completed_at = now
        # The deadline is fixed here, not at read time, so a later change to the
        # configured window cannot move a promise already made to this Adventurer.
        # Left null when the sweep is disabled: no promise was made.
        quest.confirmation_deadline_at = (
            now + auto_release_window() if auto_release_enabled() else None
        )
        quest.save(
            update_fields=[
                "status",
                "completed_at",
                "confirmation_deadline_at",
                "updated_at",
            ]
        )

        return LifecycleResult(quest=quest)


def accepted_assignment(quest: Quest) -> QuestApplication:
    # The Adventurer is whoever holds the accepted application. A quest can only
    # be confirmed from `completed`, which is only reachable after an
    # acceptance, so this cannot be missing.
    application = (
        QuestApplication.objects.filter(quest=quest, status=ApplicationStatus.ACCEPTED)
        .select_related("adventurer")
        .first()
    )
    if application is None:
        raise ServiceError(
            "This quest has no accepted adventurer",
            409,
            code=ErrorCode.QUEST_NO_ASSIGNED_ADVENTURER,
        )

    return application


def _release_and_pay(quest: Quest) -> LifecycleResult:
    """Pay out a completed quest: escrow to the Adventurer, then mark it paid.

    Shared by the Quest Giver's confirmation and the auto-release sweep, because
    the two are one operation with two triggers. A separate implementation for
    the sweep is how the automatic path would come to pay out differently from
    the manual one.

    Release first: if it fails, the quest stays `completed` and the caller can
    try again, rather than being marked paid with money stuck.
    """
    application = accepted_assignment(quest)
    release = escrow.release_escrow(quest, application.adventurer)

    quest.status = QuestStatus.PAID
    quest.paid_at = timezone.now()
    quest.save(update_fields=["status", "paid_at", "updated_at"])

    # XP and the derived level/Trust Score move with the payment, in the same
    # transaction, because `paid` is the event that earns them (FR-029). Awarding
    # them from the confirm view instead would miss the auto-release sweep, which
    # is the same payout by a different trigger.
    #
    # Imported here rather than at module level: `gamification` reads quests and
    # ratings to compute its numbers, so a top-level import in both directions
    # would be a cycle.
    from apps.gamification.services import record_quest_paid

    state = record_quest_paid(quest, application.adventurer)

    # FR-037 / story 72. The Adventurer is told the money moved, with the split
    # they can check against their statement.
    notify(
        recipient=application.adventurer,
        type=NotificationType.FUNDS_RELEASED,
        payload={
            "quest_id": quest.id,
            "amount": int(release.net + release.commission),
            "adventurer_net": int(release.net),
        },
    )

    return LifecycleResult(quest=quest, payout=release, gamification=state)


def confirm_completion(giver: User, quest_id: uuid.UUID) -> LifecycleResult:
    """Move a completed quest to `paid`.

    This is where escrow releases the funds and takes the commission.
    """
    with transaction.atomic():
        quest = owned_locked(giver, quest_id)

        if quest.status != QuestStatus.COMPLETED:
            raise ServiceError(
                "This quest is not awaiting confirmation",
                409,
                code=ErrorCode.QUEST_NOT_AWAITING_CONFIRMATION,
            )

        return _release_and_pay(quest)


def cancel_quest(
    giver: User,
    quest_id: uuid.UUID,
    reason: str = "",
) -> LifecycleResult:
    """Cancel a quest that no Adventurer has been accepted for.

    Refused once somebody is accepted: work may already have been done, and
    deciding what that is worth is exactly the dispute the product excludes. The
    Quest Giver can still refuse to confirm instead, which leaves the quest
    `completed`.
    """
    if not isinstance(reason, str):
        raise ServiceError(
            "Cancellation failed",
            400,
            {"reason": ["must be a string"]},
            code=ErrorCode.VALIDATION_ERROR,
        )
    if len(reason) > MAX_CANCELLATION_REASON:
        raise ServiceError(
            "Cancellation failed",
            400,
            {"reason": [f"must not exceed {MAX_CANCELLATION_REASON} characters"]},
            code=ErrorCode.VALIDATION_ERROR,
        )

    with transaction.atomic():
        quest = owned_locked(giver, quest_id)

        if quest.status not in {QuestStatus.OPEN, QuestStatus.APPLIED}:
            # Reached with no adventurer too: the expiry sweep sets EXPIRED, and
            # a second cancel finds CANCELLED. The condition is "this quest is
            # past the point where cancelling means anything", which is what the
            # code names.
            raise ServiceError(
                "This quest can no longer be cancelled",
                409,
                code=ErrorCode.QUEST_NOT_CANCELLABLE,
            )

        now = timezone.now()
        closed_rows = list(
            QuestApplication.objects.filter(
                quest=quest, status=ApplicationStatus.APPLIED
            ).select_related("adventurer")
        )
        closed = QuestApplication.objects.filter(
            quest=quest, status=ApplicationStatus.APPLIED
        ).update(status=ApplicationStatus.CANCELLED_BY_GIVER, decided_at=now)

        # Refund before the status change for the same reason as release: a
        # quest marked cancelled whose money stayed held would be a leak.
        escrow.refund_escrow(quest, giver)

        quest.status = QuestStatus.CANCELLED
        quest.cancelled_at = now
        quest.cancellation_reason = reason
        quest.save(
            update_fields=[
                "status",
                "cancelled_at",
                "cancellation_reason",
                "updated_at",
            ]
        )

        # The applicants are told the quest was cancelled, not that they were
        # rejected: the two outcomes mean different things (§3.12), and
        # `cancelled_by` is what lets the client say which happened.
        notify_many(
            recipients=[row.adventurer for row in closed_rows],
            type=NotificationType.QUEST_CANCELLED,
            payload={
                "quest_id": quest.id,
                "quest_title": quest.title,
                "cancelled_by": "quest_giver",
            },
        )

        return LifecycleResult(quest=quest, closed_applications=closed)


MAX_EVIDENCE_REVISIONS = 2


def request_revision(
    giver: User,
    quest_id: uuid.UUID,
    reason: str = "",
) -> LifecycleResult:
    """EC-17: Request evidence revision from the Adventurer (max 2x per quest).

    Moves a `completed` quest back to `in_progress`, clears the 48h auto-release
    deadline so escrow does not auto-release while the Adventurer is revising,
    and notifies the Adventurer. Refused once `revision_count >= 2`.
    """
    if not isinstance(reason, str):
        raise ServiceError(
            "Revision request invalid",
            400,
            {"reason": ["must be a string"]},
            code=ErrorCode.VALIDATION_ERROR,
        )
    note = reason.strip()
    if not note or len(note) > MAX_CANCELLATION_REASON:
        raise ServiceError(
            "Revision request invalid",
            400,
            {"reason": [f"must be 1 to {MAX_CANCELLATION_REASON} characters"]},
            code=ErrorCode.VALIDATION_ERROR,
        )

    with transaction.atomic():
        quest = owned_locked(giver, quest_id)

        if quest.status != QuestStatus.COMPLETED:
            raise ServiceError(
                "Revision can only be requested while completion proof is under review",
                409,
                code=ErrorCode.QUEST_NOT_AWAITING_CONFIRMATION,
            )

        if quest.revision_count >= MAX_EVIDENCE_REVISIONS:
            raise ServiceError(
                f"Maximum of {MAX_EVIDENCE_REVISIONS} revision requests per quest "
                "has been reached",
                400,
                code=ErrorCode.REVISION_LIMIT_REACHED,
            )

        accepted = (
            QuestApplication.objects.select_related("adventurer")
            .filter(quest=quest, status=ApplicationStatus.ACCEPTED)
            .first()
        )

        quest.status = QuestStatus.IN_PROGRESS
        quest.completed_at = None
        quest.confirmation_deadline_at = None
        quest.revision_count += 1
        quest.revision_note = note
        quest.save(
            update_fields=[
                "status",
                "completed_at",
                "confirmation_deadline_at",
                "revision_count",
                "revision_note",
                "updated_at",
            ]
        )

        if accepted is not None:
            notify(
                recipient=accepted.adventurer,
                type=NotificationType.QUEST_REOPENED,
                payload={
                    "quest_id": quest.id,
                    "quest_title": quest.title,
                },
            )

        return LifecycleResult(quest=quest, application=accepted)


def _locked(quest_id: uuid.UUID) -> Quest:
    quest = Quest.objects.select_for_update().filter(id=quest_id).first()
    if quest is None:
        raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)
    return quest


def owned_locked(giver: User, quest_id: uuid.UUID) -> Quest:
    quest = Quest.objects.select_for_update().filter(id=quest_id).first()
    if quest is None or quest.quest_giver.id != giver.id:
        raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)
    return quest


def _assignment(quest: Quest, adventurer: User) -> QuestApplication | None:
    """The accepted application for this quest, if it belongs to this caller."""
    return QuestApplication.objects.filter(
        quest=quest,
        adventurer=adventurer,
        status=ApplicationStatus.ACCEPTED,
    ).first()


def close_assignment(
    quest: Quest,
    application: QuestApplication,
    now: datetime,
    *,
    status: str,
    reason: str = "",
) -> None:
    """End an accepted assignment, then reopen the quest or expire it.

    Shared by the Adventurer's own cancellation (E-30) and the start-window
    timeout (T13), because the two differ only in the application status and the
    reason: in both, the assignment is over, the quest may be reassignable, and
    the money has to end up somewhere definite.

    The deadline decides the outcome, not the reason the assignment ended: a
    quest whose `expires_at` has passed cannot be reopened, because reopening it
    would advertise work that can no longer be done — and the escrow would sit
    held against a quest nobody can apply to.

    The escrow is untouched on the reopen path. The hold belongs to the quest,
    not to the assignment, so the next Adventurer inherits it and the Quest Giver
    is never asked to fund the same quest twice.
    """
    close_chat(application, now, status)
    application.status = status
    application.decided_at = now
    if reason:
        application.cancellation_reason = reason
        application.save(update_fields=["status", "decided_at", "cancellation_reason"])
    else:
        application.save(update_fields=["status", "decided_at"])

    # Audited for every path that ends an assignment: the Adventurer's own
    # cancellation, the start-window timeout, and an Admin ban. One entry per
    # assignment, with the status that records why it ended.
    audit.record(
        action=AuditAction.ASSIGNMENT_CANCELLED,
        object_type="quest",
        object_id=quest.id,
        actor=application.adventurer,
        metadata={
            "application_id": str(application.id),
            "application_status": status,
            "reason": reason or None,
            "quest_reopened": now <= quest.expires_at,
        },
    )

    if now > quest.expires_at:
        # Refunded in full, no commission: the platform earns nothing from work
        # nobody completed.
        escrow.refund_escrow(quest, quest.quest_giver)
        quest.status = QuestStatus.EXPIRED
        quest.save(update_fields=["status", "updated_at"])
        return

    # The lifecycle timestamps describe the status the quest is in, so a reopened
    # quest must not keep the previous acceptance: a client reading `accepted_at`
    # on an `open` quest would be told an assignment exists when it does not. The
    # acceptance itself is not lost — the application row keeps `decided_at` —
    # and the next approval writes a fresh one.
    quest.status = QuestStatus.OPEN
    quest.accepted_at = None
    quest.started_at = None
    quest.save(update_fields=["status", "accepted_at", "started_at", "updated_at"])


def withdraw_assignment(
    adventurer: User,
    quest_id: uuid.UUID,
    reason: str = "",
) -> LifecycleResult:
    """The Adventurer gives up an assignment they were accepted for (E-30).

    The quest reopens rather than dying, so the Quest Giver is not punished for
    an Adventurer who changed their mind — but the withdrawal counts against the
    Adventurer's completion rate, which is the only thing that makes accepting a
    quest mean something.

    Refused once the quest deadline has passed. Expiry is the deadline sweep's
    transition (T14), and it runs within minutes; performing it here would mean a
    refused request that had already moved money, which is worse than a short
    wait.
    """
    if not isinstance(reason, str):
        raise ServiceError(
            "Cancellation failed",
            400,
            {"reason": ["must be a string"]},
            code=ErrorCode.VALIDATION_ERROR,
        )
    if len(reason) > MAX_CANCELLATION_REASON:
        raise ServiceError(
            "Cancellation failed",
            400,
            {"reason": [f"must not exceed {MAX_CANCELLATION_REASON} characters"]},
            code=ErrorCode.VALIDATION_ERROR,
        )

    with transaction.atomic():
        quest = _locked(quest_id)

        application = (
            QuestApplication.objects.filter(
                quest=quest,
                adventurer=adventurer,
                status__in=[ApplicationStatus.ACCEPTED, ApplicationStatus.APPLIED],
            )
            .order_by("-applied_at")
            .first()
        )
        if application is None:
            # 404 for a stranger as well as for a previous applicant: neither
            # should learn that this quest has a live assignment.
            raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)

        now = timezone.now()

        # Case 2a: Pending application withdrawal — no Trust Score penalty,
        # allows 1x re-apply, and reverts quest to `open` if no pending apps remain.
        if application.status == ApplicationStatus.APPLIED:
            if quest.status not in {QuestStatus.OPEN, QuestStatus.APPLIED}:
                raise ServiceError(
                    "This application can no longer be cancelled",
                    409,
                    code=ErrorCode.APPLICATION_NOT_CANCELLABLE,
                )
            application.status = ApplicationStatus.WITHDRAWN_PENDING
            application.decided_at = now
            application.cancellation_reason = reason.strip()
            application.save(
                update_fields=["status", "decided_at", "cancellation_reason"]
            )

            remaining = QuestApplication.objects.filter(
                quest=quest, status=ApplicationStatus.APPLIED
            ).count()
            if remaining == 0 and quest.status == QuestStatus.APPLIED:
                quest.status = QuestStatus.OPEN
                quest.save(update_fields=["status", "updated_at"])

            return LifecycleResult(
                quest=quest,
                application=application,
                gamification=None,
            )

        if quest.status not in {QuestStatus.ACCEPTED, QuestStatus.IN_PROGRESS}:
            raise ServiceError(
                "This quest can no longer be cancelled by its adventurer",
                409,
                code=ErrorCode.APPLICATION_NOT_CANCELLABLE,
            )

        if now > quest.expires_at:
            raise ServiceError(
                "The quest deadline has passed; the expiry sweep will close it",
                409,
                code=ErrorCode.QUEST_DEADLINE_PASSED,
            )

        close_assignment(
            quest,
            application,
            now,
            status=ApplicationStatus.WITHDRAWN,
            reason=reason.strip(),
        )

        # Recomputed, not decremented: the withdrawal is now one more row in the
        # denominator, and the score is arithmetic over rows (§13.2).
        state = _recalculate(adventurer)

        # Story 31: the Quest Giver has work to re-offer, and learns it without
        # refreshing the board.
        notify(
            recipient=quest.quest_giver,
            type=NotificationType.QUEST_REOPENED,
            payload={
                "quest_id": quest.id,
                "quest_title": quest.title,
            },
        )

        return LifecycleResult(
            quest=quest,
            application=application,
            gamification=state,
        )


def due_for_assignment_timeout(moment: datetime | None = None) -> QuerySet[Quest]:
    """Accepted quests whose start window has closed without the work starting."""
    moment = moment or timezone.now()
    grace = timedelta(hours=settings.ASSIGNMENT_START_GRACE_HOURS)
    return Quest.objects.filter(
        status=QuestStatus.ACCEPTED,
        start_by__lt=moment - grace,
    )


def timeout_assignments(now: datetime | None = None) -> list[Quest]:
    """Time out assignments nobody started, and free the quest again (T13).

    This is what stops a ghosted acceptance from freezing a quest: without it an
    Adventurer who is accepted and disappears holds the quest and its escrow
    until `expires_at`, and the Quest Giver cannot re-offer the work.

    The quest reopens when its deadline is still ahead and expires with a full
    refund when it is not — the same branch E-30 takes, because it is the same
    situation with a different trigger.

    One quest per transaction, and a quest that moved on since the due list was
    taken is skipped, so re-running the sweep is a no-op and one broken row
    cannot strand the batch.
    """
    moment = now or timezone.now()
    due = list(due_for_assignment_timeout(moment).values_list("id", flat=True))

    timed_out: list[Quest] = []
    for quest_id in due:
        with transaction.atomic():
            quest = Quest.objects.select_for_update().filter(id=quest_id).first()
            # Re-read under the lock: the Adventurer may have started the work,
            # or cancelled, or a previous sweep may have run.
            if quest is None or quest.status != QuestStatus.ACCEPTED:
                continue
            if moment <= start_window_closes_at(quest):
                continue

            application = (
                QuestApplication.objects.filter(
                    quest=quest, status=ApplicationStatus.ACCEPTED
                )
                .select_related("adventurer")
                .first()
            )
            if application is None:
                # An accepted quest with no accepted application is a data fault;
                # leave it for the deadline sweep rather than inventing a state.
                logger.warning(
                    "Quest %s is accepted with no accepted application", quest.id
                )
                continue

            try:
                close_assignment(
                    quest, application, moment, status=ApplicationStatus.TIMED_OUT
                )
                _recalculate(application.adventurer)
                # T13: the Quest Giver learns the assignment lapsed, and whether
                # the quest is re-offerable or already expired.
                notify(
                    recipient=quest.quest_giver,
                    type=NotificationType.ASSIGNMENT_TIMED_OUT,
                    payload={
                        "quest_id": quest.id,
                        "quest_title": quest.title,
                        "application_id": application.id,
                        "reopened": quest.status == QuestStatus.OPEN,
                    },
                )
            except ServiceError as exc:
                logger.warning(
                    "Timing out the assignment on quest %s failed: %s", quest.id, exc
                )
                continue

            timed_out.append(quest)

    return timed_out


def _recalculate(user: User) -> Any:
    """Refresh an Adventurer's cached numbers after their history changed.

    Imported here rather than at module level: `gamification` reads quests to
    compute the numbers, so a top-level import in both directions is a cycle.
    """
    from apps.gamification.services import recalculate

    return recalculate(user)


# The statuses that a deadline closes. `completed` is absent on purpose: the work
# is done and the Quest Giver owes a confirmation, so the deadline no longer
# decides anything. `paid` and `cancelled` are already terminal.
EXPIRABLE_STATUSES = (
    QuestStatus.OPEN,
    QuestStatus.APPLIED,
    QuestStatus.ACCEPTED,
    QuestStatus.IN_PROGRESS,
)


def due_for_expiry(moment: datetime | None = None) -> QuerySet[Quest]:
    """Quests whose deadline has passed and whose status still allows expiry."""
    return Quest.objects.filter(
        status__in=EXPIRABLE_STATUSES,
        expires_at__lt=moment or timezone.now(),
    )


def expire_quests(now: datetime | None = None) -> list[Quest]:
    """Expire every quest whose deadline has passed without completion.

    Which statuses expire:

    - `open` and `applied` — nobody was ever accepted, so the deadline is the
      end of the attempt.
    - `accepted` and `in_progress` — the Adventurer held the assignment and did
      not finish. Leaving these alone is what would strand a quest, and later
      its escrow, forever.

    `completed` does not expire: the work is done and the Quest Giver owes a
    confirmation. `paid` and `cancelled` are already terminal.

    An `accepted` quest whose start window has also closed is skipped: T13 owns
    that row and records the application as `timed_out` rather than `expired`,
    which is the difference between "never started" and "ran out of time" in the
    Trust Score. Both sweeps check this, so running them in either order — or
    only one of them — cannot produce two different answers for the same quest.

    Each quest is expired in its own transaction, so one failure cannot strand a
    batch. A quest that is already terminal is skipped rather than re-transitioned,
    which makes re-running the sweep a no-op.
    """
    moment = now or timezone.now()
    due = list(due_for_expiry(moment).values_list("id", flat=True))

    expired: list[Quest] = []
    for quest_id in due:
        with transaction.atomic():
            quest = Quest.objects.select_for_update().filter(id=quest_id).first()
            # Re-read under the lock: another sweep, or the owner's own
            # cancellation, may have moved it since the id list was taken.
            if quest is None or quest.status not in EXPIRABLE_STATUSES:
                continue
            if quest.expires_at >= moment:
                continue
            if quest.status == QuestStatus.ACCEPTED and moment > start_window_closes_at(
                quest
            ):
                # T13's row: the Adventurer never started, so the application
                # becomes `timed_out` there and the timeout sweep does the
                # reopen-or-expire branch. Expiring it here would record a
                # different application status for the same event.
                continue

            # Undecided applications are closed rather than left pending, so no
            # applicant waits on a quest that can no longer be decided.
            closed_rows = list(
                QuestApplication.objects.filter(
                    quest=quest,
                    status__in=[ApplicationStatus.APPLIED, ApplicationStatus.ACCEPTED],
                ).select_related("adventurer")
            )
            QuestApplication.objects.filter(
                quest=quest, status=ApplicationStatus.APPLIED
            ).update(status=ApplicationStatus.EXPIRED, decided_at=moment)

            for row in closed_rows:
                if row.status == ApplicationStatus.ACCEPTED:
                    close_chat(row, moment, ApplicationStatus.EXPIRED)

            # An accepted assignment is closed the same way: the Adventurer did
            # not deliver, and the application records that outcome.
            QuestApplication.objects.filter(
                quest=quest, status=ApplicationStatus.ACCEPTED
            ).update(status=ApplicationStatus.EXPIRED, decided_at=moment)

            refund = escrow.refund_escrow(quest, quest.quest_giver)

            quest.status = QuestStatus.EXPIRED
            quest.save(update_fields=["status", "updated_at"])

            # T10/T14: the giver is told the quest ended and what came back; every
            # closed applicant is told the quest was cancelled by the deadline,
            # which is not the same as being rejected (§3.12, §16.2).
            notify(
                recipient=quest.quest_giver,
                type=NotificationType.QUEST_EXPIRED,
                payload={
                    "quest_id": quest.id,
                    "refunded_amount": int(refund.amount) if refund is not None else 0,
                },
            )
            notify_many(
                recipients=[row.adventurer for row in closed_rows],
                type=NotificationType.QUEST_CANCELLED,
                payload={
                    "quest_id": quest.id,
                    "quest_title": quest.title,
                    "cancelled_by": "system_expiry",
                },
            )

            expired.append(quest)

    return expired


def due_for_auto_release(moment: datetime | None = None) -> QuerySet[Quest]:
    """Completed quests whose stored confirmation deadline has passed.

    `confirmation_deadline_at__lte` excludes rows with no deadline on their own:
    SQL never satisfies a comparison against NULL, which is the right answer here
    — a quest completed while the sweep was disabled was never promised a
    release, and enabling the sweep later must not pay it out retroactively.
    """
    return Quest.objects.filter(
        status=QuestStatus.COMPLETED,
        confirmation_deadline_at__lte=moment or timezone.now(),
    )


def auto_release_quests(now: datetime | None = None) -> list[Quest]:
    """Pay out completed quests whose Quest Giver has gone quiet.

    The Adventurer did the work; the payer's silence must not keep the money in
    escrow forever. After `AUTO_RELEASE_HOURS` the platform confirms on their
    behalf and the payout is identical to a manual confirmation, because it is
    the same call.

    Returns nothing when `AUTO_RELEASE_ENABLED` is off. That is not the same fact
    as "nothing is due": a deployment with the sweep disabled has a backlog by
    design, and the command reports which of the two it is.

    Each quest is released in its own transaction under a row lock, and a quest
    that moved on since the due list was taken is skipped — the Quest Giver may
    have confirmed, or a previous sweep may have run. That makes a re-run a
    no-op.

    A quest that fails to release is logged and left alone rather than aborting
    the sweep: one broken row must not hold up everybody else's payout, and the
    quest stays `completed` so the next run retries it.
    """
    if not auto_release_enabled():
        logger.info("Auto-release is disabled; leaving completed quests unpaid")
        return []

    moment = now or timezone.now()
    due = list(due_for_auto_release(moment).values_list("id", flat=True))

    released: list[Quest] = []
    for quest_id in due:
        with transaction.atomic():
            quest = Quest.objects.select_for_update().filter(id=quest_id).first()
            # Re-read under the lock: the due list was taken outside it, and a
            # confirmation or another sweep may have moved this row since.
            if quest is None or quest.status != QuestStatus.COMPLETED:
                continue
            if (
                quest.confirmation_deadline_at is None
                or quest.confirmation_deadline_at > moment
            ):
                continue

            try:
                released.append(_release_and_pay(quest).quest)
            except ServiceError as exc:
                logger.warning(
                    "Auto-release of quest %s failed and will be retried: %s",
                    quest.id,
                    exc,
                )

    return released
