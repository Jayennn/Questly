"""Publishing a quest.

The listings moved to `apps.quests.selectors.publishing`, per AGENTS.md's split:
services mutate, selectors read. What stays here is the write — the verification
gate, the validated create, and the escrow hold, in one transaction.
"""

from collections.abc import Mapping
from typing import Any, cast

from django.db import transaction

from apps.quests.enums import ApplicationStatus
from apps.quests.models import Quest, QuestApplication
from apps.quests.serializers import QuestCreateSerializer
from apps.users.enums import AccountStatus, VerificationStatus
from apps.users.models import User
from apps.wallet.services import escrow
from config.errors import ErrorCode, ServiceError


def publish_quest(user: User, data: Mapping[str, Any]) -> Quest:
    """Publish a quest, which is a money-moving capability in the product.

    The verification gate applies before anything else: a caller who may not
    publish should not learn whether they can afford it.
    """
    if user.verification_status != VerificationStatus.VERIFIED:
        raise ServiceError(
            "Only verified accounts can publish a quest",
            403,
            code=ErrorCode.IDENTITY_VERIFICATION_REQUIRED,
        )

    serializer = QuestCreateSerializer(data=data)
    if not serializer.is_valid():
        raise ServiceError(
            "Quest validation failed",
            400,
            cast(Any, serializer.errors),
            code=ErrorCode.QUEST_INVALID,
        )

    # The quest and its hold are one transaction: a published quest with no money
    # behind it is an unfunded commitment, and a hold with no quest is money in
    # limbo.
    with transaction.atomic():
        quest = cast(Quest, serializer.save(quest_giver=user))
        escrow.hold_for_quest(user, quest)

    return quest


def pending_application_count(quest: Quest) -> int:
    return QuestApplication.objects.filter(
        quest=quest,
        status=ApplicationStatus.APPLIED,
        adventurer__account_status=AccountStatus.ACTIVE,
    ).count()
