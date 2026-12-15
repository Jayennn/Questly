"""What one application looks like in a response."""

from apps.quests.models import QuestApplication
from apps.users.enums import AccountStatus


def application_payload(
    application: QuestApplication,
    *,
    include_moderation_state: bool = False,
) -> dict:
    """One application as a Quest Giver sees it.

    `account_status` and `verification_status` are included because a candidate
    may have been sanctioned after applying, and the Quest Giver needs to see
    that before choosing. They are moderation state, so they appear only on the
    owner-facing applicant list, never on the applicant's own view.
    """
    adventurer = application.adventurer
    payload = {
        "id": str(application.id),
        "quest_id": str(application.quest.id),
        "adventurer": {
            "id": str(adventurer.id),
            "username": adventurer.username,
            "level": adventurer.level,
            "trust_score": str(adventurer.trust_score),
        },
        "status": application.status,
        "message": application.message,
        "applied_at": application.applied_at.isoformat(),
        "decided_at": (
            application.decided_at.isoformat() if application.decided_at else None
        ),
    }

    if include_moderation_state:
        payload["adventurer"]["account_status"] = adventurer.account_status
        payload["adventurer"]["verification_status"] = adventurer.verification_status
        payload["is_suspended"] = adventurer.account_status == AccountStatus.SUSPENDED

    return payload


__all__ = [
    "application_payload",
]
