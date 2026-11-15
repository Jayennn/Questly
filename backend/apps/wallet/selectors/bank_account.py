"""Reading a user's saved destinations."""

import uuid
from typing import Any

from apps.users.models import User
from apps.wallet.models import BankAccount
from config.errors import ErrorCode, ServiceError


def get_user_bank_accounts(user: User) -> list[BankAccount]:
    """Every saved account for `user`, newest first.

    Unpaginated on purpose: a person saves a handful, and a picker that pages is
    worse than a list that is slightly long. If it ever grows past a screen, the
    fix is a limit here, not a page parameter a client must thread through.
    """
    return list(BankAccount.objects.filter(user=user))


def get_user_bank_account(user: User, account_id: Any) -> BankAccount:
    """One saved account, scoped to its owner.

    This is the ownership check every caller needs, in the one place it can be
    written once. 404 rather than 403 for someone else's row: whether an id exists
    is not something a stranger needs to learn.
    """
    try:
        parsed = uuid.UUID(str(account_id))
    except (ValueError, AttributeError, TypeError) as exc:
        raise ServiceError(
            "The bank account is required",
            400,
            {"bank_account_id": ["must be the id of one of your saved accounts"]},
            code=ErrorCode.BANK_ACCOUNT_REQUIRED,
        ) from exc

    account = BankAccount.objects.filter(pk=parsed, user=user).first()
    if account is None:
        raise ServiceError(
            "Bank account not found", 404, code=ErrorCode.BANK_ACCOUNT_NOT_FOUND
        )
    return account
