"""Saved bank accounts: the writes.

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

The reads live in `apps.wallet.selectors.bank_account`, per AGENTS.md's split:
services mutate, selectors read.
"""

import uuid
from collections.abc import Mapping
from typing import Any

from django.db import IntegrityError
from django.db import transaction as db_transaction

from apps.users.models import User
from apps.wallet.enums import SUPPORTED_BANKS, NameCheckedBy, WithdrawalStatus
from apps.wallet.models import BankAccount, Withdrawal
from apps.wallet.selectors.bank_account import get_user_bank_account
from apps.wallet.services.identity import names_match, verified_legal_name
from config.errors import ErrorCode, ServiceError


def _validated_fields(data: Mapping[str, Any]) -> dict[str, str]:
    """The three destination fields, or a refusal naming the one that is wrong."""
    bank_code = str(data.get("bank_code") or "").strip().upper()
    if bank_code not in SUPPORTED_BANKS:
        raise ServiceError(
            "Unsupported bank",
            400,
            {"bank_code": [f"must be one of {sorted(SUPPORTED_BANKS)}"]},
            code=ErrorCode.BANK_UNSUPPORTED,
        )

    account_number = str(data.get("account_number") or "").strip()
    if not (account_number.isdigit() and 6 <= len(account_number) <= 20):
        raise ServiceError(
            "The account number must be 6 to 20 digits",
            400,
            {"account_number": ["must be 6 to 20 digits"]},
            code=ErrorCode.BANK_ACCOUNT_NUMBER_INVALID,
        )

    holder = " ".join(str(data.get("account_holder_name") or "").split())
    if len(holder) < 3:
        raise ServiceError(
            "The account holder name is required",
            400,
            {"account_holder_name": ["must be at least 3 characters"]},
            code=ErrorCode.BANK_ACCOUNT_HOLDER_INVALID,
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
            code=ErrorCode.BANK_ACCOUNT_HOLDER_MISMATCH,
        )

    # EC-21: Prevent sharing the same bank account number across different users.
    if (
        BankAccount.objects.filter(
            bank_code=fields["bank_code"],
            account_number=fields["account_number"],
        )
        .exclude(user=user)
        .exists()
    ):
        raise ServiceError(
            "This bank account number is already registered to another account",
            400,
            code=ErrorCode.BANK_ACCOUNT_IN_USE,
        )

    # The first destination the user saves becomes the default. There is no
    # "no default yet" state to remember: the withdrawal screen starts from
    # whatever is marked, and a user's first account is where their money
    # would go. Done inside the insert's transaction, so the read of "how many
    # do I have" and the write cannot interleave with another save.
    is_first = not BankAccount.objects.filter(user=user).exists()

    try:
        with db_transaction.atomic():
            return BankAccount.objects.create(
                user=user,
                is_default=is_first,
                name_checked_by=NameCheckedBy.IDENTITY,
                **fields,
            )
    except IntegrityError as exc:
        # Two constraints can fire here, and the difference matters to the
        # caller: a duplicate destination is a refusal, while losing the race
        # for *first* account is not — the destination is still new and simply
        # does not get the flag.
        saved = BankAccount.objects.filter(
            user=user,
            bank_code=fields["bank_code"],
            account_number=fields["account_number"],
        ).first()
        if saved is not None:
            # The unique constraint is the authority; this translates it. A
            # second identical row would appear in the picker as two rows a
            # user cannot tell apart, and picking either is the same payout.
            raise ServiceError(
                "This bank account is already saved",
                409,
                code=ErrorCode.BANK_ACCOUNT_ALREADY_SAVED,
            ) from exc

        # The single-default constraint refused the flag, not the row: another
        # save committed its default in the gap between the count and the
        # insert. Save this destination without one.
        with db_transaction.atomic():
            return BankAccount.objects.create(
                user=user,
                is_default=False,
                name_checked_by=NameCheckedBy.IDENTITY,
                **fields,
            )


def set_default(user: User, account_id: Any, *, is_default: bool = True) -> BankAccount:
    """Name one account the default, or take that name away.

    Setting one unsets the previous default in the same transaction, so no
    reader can observe two defaults at once — the state a pre-selected
    destination must not be able to reach. Clearing only unsets this row;
    another account is not promoted, because a promotion would name a payout
    destination nobody chose.
    """
    account = get_user_bank_account(user, account_id)

    with db_transaction.atomic():
        if is_default:
            BankAccount.objects.filter(user=user).exclude(pk=account.pk).update(
                is_default=False
            )
        BankAccount.objects.filter(pk=account.pk).update(is_default=is_default)

    # Re-read rather than trusting the in-flight instance: the refresh is what
    # makes the return value the row as it is now stored, not as this caller
    # wished it.
    account.refresh_from_db()
    return account


def delete(user: User, account_id: Any) -> uuid.UUID:
    """Remove a saved account, returning the id that was removed.

    A hard delete: the row holds no history. Every payout that used it copied the
    destination onto itself, and its `bank_account` reference is `SET_NULL`, so
    nothing that matters is lost.

    Returns the id rather than the instance because Django clears the primary key
    on delete, and a caller handed the instance would read `account.id` as `None`.
    """
    account = get_user_bank_account(user, account_id)
    with db_transaction.atomic():
        locked = BankAccount.objects.select_for_update().get(pk=account.pk)
        # EC-20: Block deletion while a payout to this bank account is in flight.
        in_flight = Withdrawal.objects.filter(
            bank_account=locked,
            status=WithdrawalStatus.PROCESSING,
        ).exists()
        if in_flight:
            raise ServiceError(
                "This bank account cannot be deleted while a withdrawal is pending or "
                "processing",
                400,
                code=ErrorCode.BANK_ACCOUNT_HAS_PENDING_WITHDRAWAL,
            )
        deleted_id = locked.id
        locked.delete()
    return deleted_id
