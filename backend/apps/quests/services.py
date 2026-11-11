"""Quest application transitions.

Each function here performs one state change inside a single transaction with
the quest row locked, because the rules are races as much as they are checks:

- two applicants applying at once must not both create a live application;
- two approvals of different applicants must not both succeed, which would
  leave a quest with two accepted Adventurers.

The partial unique indexes on QuestApplication are the last line of defence;
locking is what turns a constraint violation into a readable 409.
"""

import uuid
from dataclasses import dataclass

from django.db import transaction
from django.utils import timezone

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.users.enums import AccountStatus, VerificationStatus
from apps.users.models import User


class TransitionError(Exception):
    """A transition was refused. The message is safe to return to a client."""

    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class ApplyResult:
    application: QuestApplication
    quest: Quest


@dataclass(frozen=True)
class DecisionResult:
    application: QuestApplication
    quest: Quest
    decided_count: int


def apply_to_quest(
    adventurer: User,
    quest_id: uuid.UUID,
    message: str = "",
) -> ApplyResult:
    """Apply for a quest (E-26).

    Checks run in the contract's fixed order, so a request that fails several
    conditions always receives the same answer. The quest row is locked before
    the duplicate check so that two concurrent applications cannot both pass it.
    """
    if adventurer.account_status == AccountStatus.SUSPENDED:
        raise TransitionError("Account is suspended", 403)

    if adventurer.verification_status != VerificationStatus.VERIFIED:
        raise TransitionError("Only verified accounts can apply", 403)

    with transaction.atomic():
        quest = (
            Quest.objects.select_for_update()
            .select_related("quest_giver")
            .filter(id=quest_id)
            .first()
        )

        if quest is None:
            raise TransitionError("Quest not found", 404)

        if quest.quest_giver.id == adventurer.id:
            raise TransitionError("You cannot apply to your own quest", 403)

        if quest.status not in {QuestStatus.OPEN, QuestStatus.APPLIED}:
            raise TransitionError("This quest is no longer accepting applications", 409)

        if quest.expires_at <= timezone.now():
            raise TransitionError("This quest has expired", 409)

        if adventurer.level < quest.minimum_level:
            raise TransitionError(
                f"This quest requires level {quest.minimum_level}", 403
            )

        already = QuestApplication.objects.filter(
            quest=quest,
            adventurer=adventurer,
            status__in=[ApplicationStatus.APPLIED, ApplicationStatus.ACCEPTED],
        ).exists()
        if already:
            raise TransitionError("You have already applied to this quest", 409)

        application = QuestApplication.objects.create(
            quest=quest,
            adventurer=adventurer,
            message=message,
        )

        # The first application moves the quest out of the Guild; further ones
        # leave it here. It stays applicable either way.
        if quest.status == QuestStatus.OPEN:
            quest.status = QuestStatus.APPLIED
            quest.save(update_fields=["status", "updated_at"])

        return ApplyResult(application=application, quest=quest)


def approve_application(
    giver: User,
    quest_id: uuid.UUID,
    application_id: uuid.UUID,
) -> DecisionResult:
    """Accept one applicant and reject every other pending one (E-28)."""
    with transaction.atomic():
        quest = Quest.objects.select_for_update().filter(id=quest_id).first()

        if quest is None or quest.quest_giver.id != giver.id:
            # A non-owner learns nothing about whether the quest exists.
            raise TransitionError("Quest not found", 404)

        application = QuestApplication.objects.filter(
            id=application_id, quest=quest
        ).first()
        if application is None:
            raise TransitionError("Application not found", 404)

        if quest.status != QuestStatus.APPLIED:
            raise TransitionError(
                "This quest is no longer awaiting a decision", 409
            )

        if application.status != ApplicationStatus.APPLIED:
            raise TransitionError("This application is no longer decidable", 409)

        # Re-checked here, not only at apply time: an Adventurer who was
        # verified when applying may have been sanctioned since, and approving
        # would hand them the work and the precise location.
        applicant = application.adventurer
        if applicant.account_status != AccountStatus.ACTIVE:
            raise TransitionError("This applicant's account is not active", 409)
        if applicant.verification_status != VerificationStatus.VERIFIED:
            raise TransitionError("This applicant is no longer verified", 409)

        now = timezone.now()
        application.status = ApplicationStatus.ACCEPTED
        application.decided_at = now
        application.save(update_fields=["status", "decided_at"])

        rejected = QuestApplication.objects.filter(
            quest=quest, status=ApplicationStatus.APPLIED
        ).update(status=ApplicationStatus.REJECTED, decided_at=now)

        quest.status = QuestStatus.ACCEPTED
        quest.save(update_fields=["status", "updated_at"])

        return DecisionResult(
            application=application,
            quest=quest,
            decided_count=rejected,
        )


def reject_application(
    giver: User,
    quest_id: uuid.UUID,
    application_id: uuid.UUID,
) -> DecisionResult:
    """Reject one applicant (E-29).

    The quest returns to `open` only when no undecided application remains, so
    it is never left in `applied` with nothing to decide.
    """
    with transaction.atomic():
        quest = Quest.objects.select_for_update().filter(id=quest_id).first()

        if quest is None or quest.quest_giver.id != giver.id:
            raise TransitionError("Quest not found", 404)

        application = QuestApplication.objects.filter(
            id=application_id, quest=quest
        ).first()
        if application is None:
            raise TransitionError("Application not found", 404)

        if application.status != ApplicationStatus.APPLIED:
            raise TransitionError("This application is no longer decidable", 409)

        now = timezone.now()
        application.status = ApplicationStatus.REJECTED
        application.decided_at = now
        application.save(update_fields=["status", "decided_at"])

        remaining = QuestApplication.objects.filter(
            quest=quest, status=ApplicationStatus.APPLIED
        ).count()

        if remaining == 0 and quest.status == QuestStatus.APPLIED:
            quest.status = QuestStatus.OPEN
            quest.save(update_fields=["status", "updated_at"])

        return DecisionResult(
            application=application,
            quest=quest,
            decided_count=remaining,
        )
