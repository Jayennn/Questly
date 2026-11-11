"""The rest of the quest lifecycle: start, complete, confirm, cancel.

Each transition locks the quest row and re-reads its status, so two requests
cannot both advance the same quest — the same rule the decision endpoints use.

The product's terminal states are `paid` and `cancelled`, and both are reached
here. Escrow does not exist yet, so `paid` currently means "the Quest Giver
accepted the work" rather than "funds were released"; the ledger will attach to
this transition without changing it.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.users.models import User
from apps.wallet.services import escrow
from config.errors import ServiceError

MAX_CANCELLATION_REASON = 300


@dataclass(frozen=True)
class LifecycleResult:
    quest: Quest
    # Applications closed by the transition, where the transition closes any.
    closed_applications: int = 0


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
            raise ServiceError("Quest not found", 404)

        if quest.status != QuestStatus.ACCEPTED:
            raise ServiceError("This quest is not waiting to be started", 409)

        deadline = quest.start_by + timedelta(
            hours=settings.ASSIGNMENT_START_GRACE_HOURS
        )
        if timezone.now() > deadline:
            raise ServiceError("The start window for this quest has closed", 409)

        quest.status = QuestStatus.IN_PROGRESS
        quest.started_at = timezone.now()
        quest.save(update_fields=["status", "started_at", "updated_at"])

        return LifecycleResult(quest=quest)


def complete_work(adventurer: User, quest_id: uuid.UUID) -> LifecycleResult:
    """Move an in-progress quest to `completed`.

    The contract reaches this state through evidence upload (E-34), which needs
    private object storage and image moderation. Neither exists in this build, so
    the Adventurer states that the work is done instead. That is a real
    difference: there is no proof attached, and the Quest Giver is asked to
    confirm on the Adventurer's word.
    """
    with transaction.atomic():
        quest = _locked(quest_id)

        application = _assignment(quest, adventurer)
        if application is None:
            raise ServiceError("Quest not found", 404)

        if quest.status != QuestStatus.IN_PROGRESS:
            raise ServiceError("This quest is not in progress", 409)

        quest.status = QuestStatus.COMPLETED
        quest.completed_at = timezone.now()
        quest.save(update_fields=["status", "completed_at", "updated_at"])

        return LifecycleResult(quest=quest)


def confirm_completion(giver: User, quest_id: uuid.UUID) -> LifecycleResult:
    """Move a completed quest to `paid`.

    This is where escrow will release the funds and take the commission. Until
    the ledger exists it records the transition only.
    """
    with transaction.atomic():
        quest = _owned_locked(giver, quest_id)

        if quest.status != QuestStatus.COMPLETED:
            raise ServiceError("This quest is not awaiting confirmation", 409)

        # The Adventurer is whoever holds the accepted application. A quest can
        # only be confirmed from `completed`, which is only reachable after an
        # acceptance, so this cannot be missing.
        application = (
            QuestApplication.objects.filter(
                quest=quest, status=ApplicationStatus.ACCEPTED
            )
            .select_related("adventurer")
            .first()
        )
        if application is None:
            raise ServiceError("This quest has no accepted adventurer", 409)

        # Release first: if it fails, the quest stays `completed` and the Quest
        # Giver can try again, rather than being marked paid with money stuck.
        escrow.release_escrow(quest, application.adventurer)

        quest.status = QuestStatus.PAID
        quest.paid_at = timezone.now()
        quest.save(update_fields=["status", "paid_at", "updated_at"])

        return LifecycleResult(quest=quest)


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
        raise ServiceError("Cancellation failed", 400, {"reason": ["must be a string"]})
    if len(reason) > MAX_CANCELLATION_REASON:
        raise ServiceError(
            "Cancellation failed",
            400,
            {"reason": [f"must not exceed {MAX_CANCELLATION_REASON} characters"]},
        )

    with transaction.atomic():
        quest = _owned_locked(giver, quest_id)

        if quest.status not in {QuestStatus.OPEN, QuestStatus.APPLIED}:
            raise ServiceError(
                "A quest with an accepted adventurer cannot be cancelled", 409
            )

        now = timezone.now()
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

        return LifecycleResult(quest=quest, closed_applications=closed)


def _locked(quest_id: uuid.UUID) -> Quest:
    quest = Quest.objects.select_for_update().filter(id=quest_id).first()
    if quest is None:
        raise ServiceError("Quest not found", 404)
    return quest


def _owned_locked(giver: User, quest_id: uuid.UUID) -> Quest:
    quest = Quest.objects.select_for_update().filter(id=quest_id).first()
    if quest is None or quest.quest_giver.id != giver.id:
        raise ServiceError("Quest not found", 404)
    return quest


def _assignment(quest: Quest, adventurer: User) -> QuestApplication | None:
    """The accepted application for this quest, if it belongs to this caller."""
    return QuestApplication.objects.filter(
        quest=quest,
        adventurer=adventurer,
        status=ApplicationStatus.ACCEPTED,
    ).first()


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

            # Undecided applications are closed rather than left pending, so no
            # applicant waits on a quest that can no longer be decided.
            QuestApplication.objects.filter(
                quest=quest, status=ApplicationStatus.APPLIED
            ).update(status=ApplicationStatus.EXPIRED, decided_at=moment)

            # An accepted assignment is closed the same way: the Adventurer did
            # not deliver, and the application records that outcome.
            QuestApplication.objects.filter(
                quest=quest, status=ApplicationStatus.ACCEPTED
            ).update(status=ApplicationStatus.EXPIRED, decided_at=moment)

            escrow.refund_escrow(quest, quest.quest_giver)

            quest.status = QuestStatus.EXPIRED
            quest.save(update_fields=["status", "updated_at"])
            expired.append(quest)

    return expired
