"""Ledger operations.

One function posts one transaction, and it refuses to post an unbalanced one.
That check is the reason the ledger is double-entry: it makes a bug in a caller
visible immediately rather than as a balance that drifts.
"""

import logging
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction as db_transaction
from django.db.models import Count, DecimalField, Max, Min, Q, Sum, Value
from django.db.models.functions import Coalesce

from apps.users.models import User
from apps.wallet.enums import AccountType, EntryDirection, EventType
from apps.wallet.models import (
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
    Wallet,
    signed_amount,
)
from config.errors import ErrorCode, ServiceError

logger = logging.getLogger(__name__)

# The counter-account for money that arrives from outside the system. Every
# credit to a user has to come from somewhere; this is that somewhere.
EXTERNAL_GATEWAY_CODE = "EXTERNAL_GATEWAY"

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class Entry:
    """One side of a posting, before it becomes a row."""

    account: LedgerAccount
    direction: str
    amount: Decimal


@dataclass(frozen=True)
class Balance:
    available: Decimal
    held: Decimal
    entry_count: int
    from_seq: int | None
    to_seq: int | None


def wallet_for(user: User) -> Wallet:
    """The user's wallet, created on first use.

    Lazy rather than created only at registration: accounts that existed before
    the wallet did still need one, and a `get_or_create` costs nothing on the
    normal path.
    """
    wallet, _ = Wallet.objects.get_or_create(user=user)
    return wallet


def account_for(user: User) -> LedgerAccount:
    """The user's available account, created on first use."""
    account, _ = LedgerAccount.objects.get_or_create(
        code=LedgerAccount.code_for_user_available(user.id),
        defaults={"account_type": AccountType.USER_AVAILABLE, "user": user},
    )
    return account


def external_account() -> LedgerAccount:
    account, _ = LedgerAccount.objects.get_or_create(
        code=EXTERNAL_GATEWAY_CODE,
        defaults={"account_type": AccountType.EXTERNAL_GATEWAY},
    )
    return account


def post(
    *,
    event_type: str,
    idempotency_key: str,
    entries: Iterable[Entry],
    reference_type: str = "",
    reference_id: uuid.UUID | None = None,
) -> LedgerTransaction:
    """Post one balanced transaction, or refuse.

    Idempotent by key: posting the same key twice returns the first transaction
    and writes nothing, which is what makes a retried credit safe.
    """
    existing = LedgerTransaction.objects.filter(idempotency_key=idempotency_key).first()
    if existing is not None:
        return existing

    lines = list(entries)
    if not lines:
        logger.error("Empty ledger transaction %s", idempotency_key)
        raise ServiceError(
            "A ledger invariant was violated",
            500,
            code=ErrorCode.LEDGER_INVARIANT_VIOLATED,
        )

    debits = sum(
        (line.amount for line in lines if line.direction == EntryDirection.DEBIT),
        ZERO,
    )
    credits = sum(
        (line.amount for line in lines if line.direction == EntryDirection.CREDIT),
        ZERO,
    )
    if debits != credits:
        # Not a client error: this is a programming mistake. The client is told
        # only that an invariant broke — the amounts are accounting structure and
        # API-STANDARD §2 forbids exposing them — while the diagnosis goes to the
        # log.
        logger.error(
            "Unbalanced ledger transaction %s: debits %s != credits %s",
            idempotency_key,
            debits,
            credits,
        )
        raise ServiceError(
            "A ledger invariant was violated",
            500,
            code=ErrorCode.LEDGER_INVARIANT_VIOLATED,
        )
    if any(line.amount <= ZERO for line in lines):
        logger.error(
            "Non-positive ledger entry in transaction %s: %s",
            idempotency_key,
            [str(line.amount) for line in lines],
        )
        raise ServiceError(
            "A ledger invariant was violated",
            500,
            code=ErrorCode.LEDGER_INVARIANT_VIOLATED,
        )

    with db_transaction.atomic():
        journal = LedgerTransaction.objects.create(
            event_type=event_type,
            idempotency_key=idempotency_key,
            reference_type=reference_type,
            reference_id=reference_id,
        )
        LedgerEntry.objects.bulk_create(
            [
                LedgerEntry(
                    transaction=journal,
                    account=line.account,
                    direction=line.direction,
                    amount=line.amount,
                )
                for line in lines
            ]
        )

    return journal


def credit(
    user: User,
    amount: Decimal,
    *,
    idempotency_key: str,
    event_type: str = EventType.TOP_UP,
    reference_type: str = "",
    reference_id: uuid.UUID | None = None,
) -> LedgerTransaction:
    """Put money into a user's available balance, from outside the system."""
    if amount <= ZERO:
        raise ServiceError(
            "The amount must be greater than zero",
            400,
            code=ErrorCode.AMOUNT_MUST_BE_POSITIVE,
        )

    return post(
        event_type=event_type,
        idempotency_key=idempotency_key,
        reference_type=reference_type,
        reference_id=reference_id,
        entries=[
            Entry(
                account=external_account(),
                direction=EntryDirection.DEBIT,
                amount=amount,
            ),
            Entry(
                account=account_for(user),
                direction=EntryDirection.CREDIT,
                amount=amount,
            ),
        ],
    )


def balance_for(account: LedgerAccount) -> Balance:
    """Derive a balance from the entries, never from a stored column.

    Held funds are not part of this build, so `held` is zero rather than absent:
    a client that renders it does not have to change shape when escrow lands.
    """
    money = DecimalField(max_digits=14, decimal_places=2)

    credits = Q(direction=EntryDirection.CREDIT)
    debits = Q(direction=EntryDirection.DEBIT)

    entries = LedgerEntry.objects.filter(account=account)

    totals = entries.aggregate(
        credited=Coalesce(
            Sum("amount", filter=credits, output_field=money),
            Value(ZERO, output_field=money),
            output_field=money,
        ),
        debited=Coalesce(
            Sum("amount", filter=debits, output_field=money),
            Value(ZERO, output_field=money),
            output_field=money,
        ),
        first=Min("id"),
        last=Max("id"),
        count=Count("id"),
    )

    return Balance(
        available=totals["credited"] - totals["debited"],
        held=ZERO,
        entry_count=totals["count"],
        from_seq=totals["first"],
        to_seq=totals["last"],
    )


def wallet_balance(user: User) -> Balance:
    return balance_for(account_for(user))


def signed(entry: LedgerEntry) -> Decimal:
    return signed_amount(entry.direction, entry.amount)
