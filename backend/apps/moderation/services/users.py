"""Moderating an account: the detail an Admin judges a report against."""

import uuid
from typing import Any

from apps.moderation.models import ModerationAction, Report, ReportTargetType
from apps.quests.models import Quest
from apps.users.models import User
from config.errors import ErrorCode, ServiceError


def read_user_for_moderation(user_id: uuid.UUID) -> dict[str, Any]:
    """E-58: one account, as an Admin judging a report against it sees it.

    `email` and `phone_number` are present because moderation requires
    identifying a person; nothing here is searchable by those values, and the
    wallet block is two derived totals so an Admin can see that a refund exists —
    not so balances can be browsed.
    """
    user = User.objects.filter(id=user_id).first()
    if user is None:
        raise ServiceError("User not found", 404, code=ErrorCode.USER_NOT_FOUND)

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
            "role": user.role,
            "is_staff": user.is_staff,
            "is_superuser": user.is_superuser,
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
