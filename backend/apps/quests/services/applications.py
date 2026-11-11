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
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.users.enums import AccountStatus, VerificationStatus
from apps.users.models import User
from config.errors import ServiceError

MAX_MESSAGE_LENGTH = 300

APPLICANT_SORTS = {
    "applied_at": "applied_at",
    "-applied_at": "-applied_at",
    "-trust_score": "-adventurer__trust_score",
    "-level": "-adventurer__level",
}


@dataclass(frozen=True)
class ApplyResult:
    application: QuestApplication
    quest: Quest


@dataclass(frozen=True)
class DecisionResult:
    application: QuestApplication
    quest: Quest
    decided_count: int


@dataclass(frozen=True)
class ApplicantList:
    applications: list[QuestApplication]
    pending_decision: int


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
        raise ServiceError("Account is suspended", 403)

    if adventurer.verification_status != VerificationStatus.VERIFIED:
        raise ServiceError("Only verified accounts can apply", 403)

    with transaction.atomic():
        quest = (
            Quest.objects.select_for_update()
            .select_related("quest_giver")
            .filter(id=quest_id)
            .first()
        )

        if quest is None:
            raise ServiceError("Quest not found", 404)

        if quest.quest_giver.id == adventurer.id:
            raise ServiceError("You cannot apply to your own quest", 403)

        # `applied` is accepted on purpose: the first application moves the quest
        # there, and further Adventurers must still be able to apply or the
        # Quest Giver would never have a choice.
        if quest.status not in {QuestStatus.OPEN, QuestStatus.APPLIED}:
            raise ServiceError(
                "This quest is no longer accepting applications", 409
            )

        if quest.expires_at <= timezone.now():
            raise ServiceError("This quest has expired", 409)

        if adventurer.level < quest.minimum_level:
            raise ServiceError(
                f"This quest requires level {quest.minimum_level}", 403
            )

        already_applied = QuestApplication.objects.filter(
            quest=quest,
            adventurer=adventurer,
            status__in=[ApplicationStatus.APPLIED, ApplicationStatus.ACCEPTED],
        ).exists()
        if already_applied:
            raise ServiceError("You have already applied to this quest", 409)

        application = QuestApplication.objects.create(
            quest=quest,
            adventurer=adventurer,
            message=message,
        )

        if quest.status == QuestStatus.OPEN:
            quest.status = QuestStatus.APPLIED
            quest.save(update_fields=["status", "updated_at"])

        return ApplyResult(application=application, quest=quest)


def list_applicants(
    giver: User,
    quest_id: uuid.UUID,
    params: Mapping[str, Any],
) -> ApplicantList:
    """The applicant list for a quest the caller owns."""
    quest = Quest.objects.filter(id=quest_id).first()
    if quest is None:
        raise ServiceError("Quest not found", 404)
    if quest.quest_giver.id != giver.id:
        # The quest's existence is already known to a caller who can name it, so
        # this is a permission refusal rather than a concealment.
        raise ServiceError("Only the quest giver can read the applicant list", 403)

    queryset = QuestApplication.objects.filter(quest=quest).select_related(
        "adventurer"
    )

    statuses = [s for s in (params.get("status") or "").split(",") if s]
    if statuses:
        unknown = [s for s in statuses if s not in ApplicationStatus.values]
        if unknown:
            raise ServiceError(
                "Invalid query parameters",
                400,
                {"status": [f"unknown: {', '.join(sorted(unknown))}"]},
            )
        queryset = queryset.filter(status__in=statuses)
    else:
        # A rejected application is history, not a decision waiting to be made.
        queryset = queryset.exclude(status=ApplicationStatus.REJECTED)

    errors: dict[str, list[str]] = {}
    trust_min = _float(params.get("trust_score_min"), "trust_score_min", errors)
    trust_max = _float(params.get("trust_score_max"), "trust_score_max", errors)
    if trust_min is not None:
        queryset = queryset.filter(adventurer__trust_score__gte=trust_min)
    if trust_max is not None:
        queryset = queryset.filter(adventurer__trust_score__lte=trust_max)

    sort = params.get("sort") or "applied_at"
    if sort not in APPLICANT_SORTS:
        errors["sort"] = [f"must be one of {sorted(APPLICANT_SORTS)}"]
    if errors:
        raise ServiceError("Invalid query parameters", 400, errors)

    rows = list(queryset.order_by(APPLICANT_SORTS[sort], "id"))

    return ApplicantList(
        applications=rows,
        pending_decision=sum(
            1 for row in rows if row.status == ApplicationStatus.APPLIED
        ),
    )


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
            raise ServiceError("Application not found", 404)

        if quest.status != QuestStatus.APPLIED:
            raise ServiceError("This quest is no longer awaiting a decision", 409)

        if application.status != ApplicationStatus.APPLIED:
            raise ServiceError("This application is no longer decidable", 409)

        # Re-checked here, not only at apply time: an Adventurer verified when
        # applying may have been sanctioned since, and accepting would hand them
        # the work and the precise location.
        applicant = application.adventurer
        if applicant.account_status != AccountStatus.ACTIVE:
            raise ServiceError("This applicant's account is not active", 409)
        if applicant.verification_status != VerificationStatus.VERIFIED:
            raise ServiceError("This applicant is no longer verified", 409)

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
            raise ServiceError("Application not found", 404)

        if application.status != ApplicationStatus.APPLIED:
            raise ServiceError("This application is no longer decidable", 409)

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
        raise ServiceError("Quest not found", 404)
    return quest


def _validate_message(message: Any) -> None:
    """A message is optional free text; anything else is a client error."""
    if not isinstance(message, str):
        raise ServiceError(
            "Application validation failed", 400, {"message": ["must be a string"]}
        )
    if len(message) > MAX_MESSAGE_LENGTH:
        raise ServiceError(
            "Application validation failed",
            400,
            {"message": [f"must not exceed {MAX_MESSAGE_LENGTH} characters"]},
        )


def _float(raw: Any, field: str, errors: dict[str, list[str]]) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        errors[field] = ["must be a number"]
        return None
    if not 0 <= value <= 100:
        errors[field] = ["must be between 0 and 100"]
        return None
    return value
