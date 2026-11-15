"""Applying for a quest, and the Quest Giver's decision.

Each transition runs in one transaction with the quest row locked, because the
rules are races as much as they are checks:

- two applicants applying at once must not both create a live application;
- two approvals of different applicants must not both succeed, which would
  leave a quest with two accepted Adventurers.

The partial unique indexes on QuestApplication are the last line of defence;
locking is what turns a constraint violation into a readable refusal.
"""

import uuid
from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.users.enums import AccountStatus, VerificationStatus
from apps.users.models import User
from config.errors import ErrorCode, ServiceError

MAX_MESSAGE_LENGTH = 300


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
    message: Any = "",
) -> ApplyResult:
    """Apply for a quest.

    Checks run in the contract's fixed order, so a request that fails several
    conditions always receives the same answer.
    """
    _validate_message(message)

    if adventurer.account_status == AccountStatus.SUSPENDED:
        raise ServiceError(
            "Account is suspended", 403, code=ErrorCode.ACCOUNT_SUSPENDED
        )

    if adventurer.verification_status != VerificationStatus.VERIFIED:
        raise ServiceError(
            "Only verified accounts can apply",
            403,
            code=ErrorCode.IDENTITY_VERIFICATION_REQUIRED,
        )

    with transaction.atomic():
        quest = (
            Quest.objects.select_for_update()
            .select_related("quest_giver")
            .filter(id=quest_id)
            .first()
        )

        if quest is None:
            raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)

        if quest.quest_giver.id == adventurer.id:
            raise ServiceError(
                "You cannot apply to your own quest",
                403,
                code=ErrorCode.CANNOT_APPLY_TO_OWN_QUEST,
            )

        # `applied` is accepted on purpose: the first application moves the quest
        # there, and further Adventurers must still be able to apply or the
        # Quest Giver would never have a choice.
        if quest.status not in {QuestStatus.OPEN, QuestStatus.APPLIED}:
            raise ServiceError(
                "This quest is no longer accepting applications",
                409,
                code=ErrorCode.QUEST_NOT_ACCEPTING_APPLICATIONS,
            )

        if quest.expires_at <= timezone.now():
            raise ServiceError(
                "This quest has expired", 409, code=ErrorCode.QUEST_EXPIRED
            )

        if adventurer.level < quest.minimum_level:
            raise ServiceError(
                f"This quest requires level {quest.minimum_level}",
                403,
                code=ErrorCode.QUEST_LEVEL_REQUIREMENT_NOT_MET,
            )

        already_applied = QuestApplication.objects.filter(
            quest=quest,
            adventurer=adventurer,
            status__in=[ApplicationStatus.APPLIED, ApplicationStatus.ACCEPTED],
        ).exists()
        if already_applied:
            raise ServiceError(
                "You have already applied to this quest",
                409,
                code=ErrorCode.APPLICATION_ALREADY_EXISTS,
            )

        application = QuestApplication.objects.create(
            quest=quest,
            adventurer=adventurer,
            message=message,
        )

        if quest.status == QuestStatus.OPEN:
            quest.status = QuestStatus.APPLIED
            quest.save(update_fields=["status", "updated_at"])

        return ApplyResult(application=application, quest=quest)


def approve_application(
    giver: User,
    quest_id: uuid.UUID,
    application_id: uuid.UUID,
) -> DecisionResult:
    """Accept one applicant and reject every other pending one."""
    with transaction.atomic():
        quest = _owned_quest_for_update(giver, quest_id)

        application = QuestApplication.objects.filter(
            id=application_id, quest=quest
        ).first()
        if application is None:
            raise ServiceError(
                "Application not found", 404, code=ErrorCode.APPLICATION_NOT_FOUND
            )

        if quest.status != QuestStatus.APPLIED:
            raise ServiceError(
                "This quest is no longer awaiting a decision",
                409,
                code=ErrorCode.QUEST_NOT_AWAITING_DECISION,
            )

        if application.status != ApplicationStatus.APPLIED:
            raise ServiceError(
                "This application is no longer decidable",
                409,
                code=ErrorCode.APPLICATION_NOT_DECIDABLE,
            )

        # Re-checked here, not only at apply time: an Adventurer verified when
        # applying may have been sanctioned since, and accepting would hand them
        # the work and the precise location.
        applicant = application.adventurer
        if applicant.account_status != AccountStatus.ACTIVE:
            raise ServiceError(
                "This applicant's account is not active",
                409,
                code=ErrorCode.APPLICANT_ACCOUNT_INACTIVE,
            )
        if applicant.verification_status != VerificationStatus.VERIFIED:
            raise ServiceError(
                "This applicant is no longer verified",
                409,
                code=ErrorCode.APPLICANT_NOT_VERIFIED,
            )

        now = timezone.now()
        application.status = ApplicationStatus.ACCEPTED
        application.decided_at = now
        application.save(update_fields=["status", "decided_at"])

        rejected = QuestApplication.objects.filter(
            quest=quest, status=ApplicationStatus.APPLIED
        ).update(status=ApplicationStatus.REJECTED, decided_at=now)

        quest.status = QuestStatus.ACCEPTED
        quest.accepted_at = now
        quest.save(update_fields=["status", "accepted_at", "updated_at"])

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
    """Reject one applicant.

    The quest returns to `open` only when no undecided application remains, so it
    is never left in `applied` with nothing to decide.
    """
    with transaction.atomic():
        quest = _owned_quest_for_update(giver, quest_id)

        application = QuestApplication.objects.filter(
            id=application_id, quest=quest
        ).first()
        if application is None:
            raise ServiceError(
                "Application not found", 404, code=ErrorCode.APPLICATION_NOT_FOUND
            )

        if application.status != ApplicationStatus.APPLIED:
            raise ServiceError(
                "This application is no longer decidable",
                409,
                code=ErrorCode.APPLICATION_NOT_DECIDABLE,
            )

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


def _owned_quest_for_update(giver: User, quest_id: uuid.UUID) -> Quest:
    """Lock the quest, refusing callers who do not own it.

    A non-owner learns nothing about whether the quest exists.
    """
    quest = Quest.objects.select_for_update().filter(id=quest_id).first()
    if quest is None or quest.quest_giver.id != giver.id:
        raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)
    return quest


def _validate_message(message: Any) -> None:
    """A message is optional free text; anything else is a client error."""
    if not isinstance(message, str):
        raise ServiceError(
            "Application validation failed",
            400,
            {"message": ["must be a string"]},
            code=ErrorCode.APPLICATION_INVALID,
        )
    if len(message) > MAX_MESSAGE_LENGTH:
        raise ServiceError(
            "Application validation failed",
            400,
            {"message": [f"must not exceed {MAX_MESSAGE_LENGTH} characters"]},
            code=ErrorCode.APPLICATION_INVALID,
        )
