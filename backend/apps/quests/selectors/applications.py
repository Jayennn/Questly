"""Reading a quest's applicants.

The writes — applying, approving and rejecting — stay in
`apps.quests.services.applications`, where the transaction and the row lock that
make them safe live.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from apps.quests.enums import ApplicationStatus
from apps.quests.models import Quest, QuestApplication
from apps.users.enums import AccountStatus
from apps.users.models import User
from config.errors import ErrorCode, ServiceError

APPLICANT_SORTS = {
    "applied_at": "applied_at",
    "-applied_at": "-applied_at",
    "-trust_score": "-adventurer__trust_score",
    "-level": "-adventurer__level",
}


@dataclass(frozen=True)
class ApplicantList:
    applications: list[QuestApplication]
    pending_decision: int


def list_applicants(
    giver: User,
    quest_id: uuid.UUID,
    params: Mapping[str, Any],
) -> ApplicantList:
    """The applicant list for a quest the caller owns."""
    quest = Quest.objects.filter(id=quest_id).first()
    if quest is None:
        raise ServiceError("Quest not found", 404, code=ErrorCode.QUEST_NOT_FOUND)
    if quest.quest_giver.id != giver.id:
        # The quest's existence is already known to a caller who can name it, so
        # this is a permission refusal rather than a concealment.
        raise ServiceError(
            "Only the quest giver can read the applicant list",
            403,
            code=ErrorCode.APPLICANT_LIST_FORBIDDEN,
        )

    queryset = QuestApplication.objects.filter(quest=quest).select_related("adventurer")

    statuses = [s for s in (params.get("status") or "").split(",") if s]
    if statuses:
        unknown = [s for s in statuses if s not in ApplicationStatus.values]
        if unknown:
            raise ServiceError(
                "Invalid query parameters",
                400,
                {"status": [f"unknown: {', '.join(sorted(unknown))}"]},
                code=ErrorCode.INVALID_QUERY_PARAMETERS,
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
        raise ServiceError(
            "Invalid query parameters",
            400,
            errors,
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )

    rows = list(queryset.order_by(APPLICANT_SORTS[sort], "id"))
    # Keep active applicants above suspended ones while preserving the chosen sort.
    rows.sort(key=lambda row: row.adventurer.account_status == AccountStatus.SUSPENDED)

    return ApplicantList(
        applications=rows,
        pending_decision=sum(
            1
            for row in rows
            if row.status == ApplicationStatus.APPLIED
            and row.adventurer.account_status == AccountStatus.ACTIVE
        ),
    )


def _float(raw: Any, field: str, errors: dict[str, list[str]]) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        errors[field] = ["must be a number"]
        return None
    return value
