"""Reading one withdrawal, or the caller's recent ones."""

import uuid

from apps.users.models import User
from apps.wallet.models import Withdrawal
from config.errors import ErrorCode, ServiceError


def get_withdrawal(user: User, withdrawal_id: uuid.UUID) -> Withdrawal:
    """One withdrawal, scoped to its owner.

    404 rather than 403 for someone else's row: whether an id exists is not
    something a stranger needs to learn.
    """
    withdrawal = Withdrawal.objects.filter(pk=withdrawal_id, user=user).first()
    if withdrawal is None:
        raise ServiceError(
            "Withdrawal not found", 404, code=ErrorCode.WITHDRAWAL_NOT_FOUND
        )
    return withdrawal


def get_recent_withdrawals(user: User, limit: int = 10) -> list[Withdrawal]:
    return list(Withdrawal.objects.filter(user=user)[:limit])
