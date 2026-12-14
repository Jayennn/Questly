"""Closing one's own account.

Soft, not hard: `User` is referenced by quests (`PROTECT`), ledger postings,
audit entries and a five-year identity-document retention rule. Deleting the row
would either fail or cascade a financial history away, so `DELETE /users/me/`
sets `account_status = deactivated`. Every read that matters already refuses a
non-active account — login and `UserJWTAuthentication` both check it — so the
account is closed to its owner without taking the record with it.

The two guards are about other people's money and other people's time:

- a quest still running (as giver or as the accepted Adventurer) would be
  stranded with nobody able to cancel or complete it;
- a payout the bank has not answered is money in flight, and an account closed
  underneath it has no one to reconcile the result.
"""

from typing import Any

from django.contrib.auth.hashers import check_password
from django.db import transaction

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.users.enums import AccountStatus
from apps.users.models import User
from apps.wallet.enums import WithdrawalStatus
from config.errors import ErrorCode, ServiceError

# Quest statuses that are still somebody's obligation. `completed` is excluded
# because the work is done and only the payout confirmation is left, which the
# auto-release sweep can finish on the giver's behalf.
RUNNING_QUEST_STATUSES = (
    QuestStatus.OPEN,
    QuestStatus.APPLIED,
    QuestStatus.ACCEPTED,
    QuestStatus.IN_PROGRESS,
)


def deactivate_account(user: User, password: Any) -> User:
    """Close the caller's account after re-checking their password.

    The password is required rather than optional: this is the one action a
    stolen session could take that cannot be undone by logging back in, and a
    token is not proof of identity.
    """
    if not isinstance(password, str) or not password:
        raise ServiceError(
            "Password is required",
            400,
            {"password": ["is required"]},
            code=ErrorCode.VALIDATION_ERROR,
        )

    if not check_password(password, user.password):
        raise ServiceError(
            "Password is incorrect", 403, code=ErrorCode.INVALID_CREDENTIALS
        )

    _refuse_if_running(user)

    with transaction.atomic():
        user.account_status = AccountStatus.DEACTIVATED
        user.save(update_fields=["account_status", "updated_at"])

    return user


def _refuse_if_running(user: User) -> None:
    """Refuse while a quest or a payout is still in flight."""
    # Imported here: `apps.quests.models` imports `apps.users.models`, and a
    # module-level import would make the app registry order decide whether this
    # module can load.
    from apps.quests.models import Quest, QuestApplication

    if (
        Quest.objects.filter(
            quest_giver=user, status__in=RUNNING_QUEST_STATUSES
        ).exists()
        or QuestApplication.objects.filter(
            adventurer=user,
            status=ApplicationStatus.ACCEPTED,
            quest__status__in=(QuestStatus.ACCEPTED, QuestStatus.IN_PROGRESS),
        ).exists()
    ):
        raise ServiceError(
            "Finish or cancel your active quests before closing the account",
            409,
            code=ErrorCode.ACCOUNT_HAS_ACTIVE_QUESTS,
        )

    from apps.wallet.models import Withdrawal

    if Withdrawal.objects.filter(
        user=user, status=WithdrawalStatus.PROCESSING
    ).exists():
        raise ServiceError(
            "A withdrawal is still being processed",
            409,
            code=ErrorCode.ACCOUNT_HAS_PENDING_WITHDRAWAL,
        )
