"""Saved bank accounts: the destination a withdrawal points at.

The account is validated once, when it is saved, and the user picks one per
withdrawal. Two consequences worth stating, because both are choices:

- **No default account.** A default is a silent destination, and the failure mode
  of a silent destination is money sent to the wrong place by someone in a hurry.
  Selecting the account is one tap; being wrong is a support ticket and a reversal.
- **Deleting is allowed and cheap.** Nothing about a past payout depends on this
  row: `Withdrawal` copied the destination at creation. A saved account is a
  convenience, not a record, so a user can remove one without a history rewrite.

The name check happens here so that the expensive part of a withdrawal — the
gateway call — never happens for a destination that could not have been accepted.
`withdrawals.py` checks again at payout time; see `identity.py` for why both.
"""

import uuid
from collections.abc import Mapping
from typing import Any

from django.db import IntegrityError
from django.db import transaction as db_transaction

from apps.users.models import User
from apps.wallet.enums import SUPPORTED_BANKS, NameCheckedBy
from apps.wallet.models import BankAccount
from apps.wallet.services.identity import names_match, verified_legal_name
from config.errors import ServiceError


def _validated_fields(data: Mapping[str, Any]) -> dict[str, str]:
    """The three destination fields, or a refusal naming the one that is wrong."""
    bank_code = str(data.get("bank_code") or "").strip().upper()
    if bank_code not in SUPPORTED_BANKS:
        raise ServiceError(
            "Unsupported bank",
            400,
            {"bank_code": [f"must be one of {sorted(SUPPORTED_BANKS)}"]},
        )

    account_number = str(data.get("account_number") or "").strip()
    if not (account_number.isdigit() and 6 <= len(account_number) <= 20):
        raise ServiceError(
            "The account number must be 6 to 20 digits",
            400,
            {"account_number": ["must be 6 to 20 digits"]},
        )

    holder = " ".join(str(data.get("account_holder_name") or "").split())
    if len(holder) < 3:
        raise ServiceError(
            "The account holder name is required",
            400,
            {"account_holder_name": ["must be at least 3 characters"]},
        )

    return {
        "bank_code": bank_code,
        "account_number": account_number,
        "account_holder_name": holder,
    }


def add(user: User, data: Mapping[str, Any]) -> BankAccount:
    """Save a destination, after checking its holder is the verified identity.

    `name_checked_by` is written as `identity` and nothing else: the comparison is
    against the KTP legal name. Recording `provider` here would claim an inquiry
    to the bank that this build does not make.
    """
    fields = _validated_fields(data)

    legal_name = verified_legal_name(user)
    if not names_match(fields["account_holder_name"], legal_name):
        raise ServiceError(
            "The account holder name must match your verified identity",
            403,
            {"account_holder_name": [f"must match {legal_name}"]},
        )

    try:
        with db_transaction.atomic():
            return BankAccount.objects.create(
                user=user,
                name_checked_by=NameCheckedBy.IDENTITY,
                **fields,
            )
    except IntegrityError as exc:
        # The unique constraint is the authority; this translates it. A second
        # identical row would appear in the picker as two rows a user cannot tell
        # apart, and picking either would be the same payout.
        raise ServiceError("This bank account is already saved", 409) from exc


def owned(user: User, account_id: Any) -> BankAccount:
    """One saved account, scoped to its owner.

    404 rather than 403 for someone else's row, for the same reason
    `read_withdrawal` answers 404: whether an id exists is not something a
    stranger needs to learn.
    """
    try:
        parsed = uuid.UUID(str(account_id))
    except (ValueError, AttributeError, TypeError) as exc:
        raise ServiceError(
            "The bank account is required",
            400,
            {"bank_account_id": ["must be the id of one of your saved accounts"]},
        ) from exc

    account = BankAccount.objects.filter(pk=parsed, user=user).first()
    if account is None:
        raise ServiceError("Bank account not found", 404)
    return account


def list_for_user(user: User) -> list[BankAccount]:
    """Every saved account, newest first.

    Unpaginated on purpose: a person saves a handful, and a picker that pages is
    worse than a list that is slightly long. If it ever grows past a screen, the
    fix is a limit here, not a page parameter a client must thread through.
    """
    return list(BankAccount.objects.filter(user=user))


def delete(user: User, account_id: Any) -> uuid.UUID:
    """Remove a saved account, returning the id that was removed.

    A hard delete: the row holds no history. Every payout that used it copied the
    destination onto itself, and its `bank_account` reference is `SET_NULL`, so
    nothing that matters is lost.

    Returns the id rather than the instance because Django clears the primary key
    on delete, and a caller handed the instance would read `account.id` as `None`.
    """
    account = owned(user, account_id)
    deleted_id = account.id
    account.delete()
    return deleted_id
