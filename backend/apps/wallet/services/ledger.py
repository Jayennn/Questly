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

from django.db import IntegrityError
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


def _matches_existing(
    journal: LedgerTransaction,
    *,
    event_type: str,
    reference_type: str,
    reference_id: uuid.UUID | None,
    lines: list[Entry],
) -> bool:
    """Whether an existing transaction is *this* operation under that key.

    An idempotency key is a promise that repeating the call is harmless. It is
    not a promise that the call means the same thing: a caller that reuses a key
    with a different amount, a different set of accounts, or a different business
    reference has a bug, and returning the earlier transaction would hide it —
    the caller would be told its money moved when a different operation moved it.

    So the payload is compared. `LedgerEntry` carries no currency column (every
    posting in this build is IDR), so the comparable surface is the event type,
    the reference, and the multiset of `(account, direction, amount)`.
    """
    if journal.event_type != event_type:
        return False
    if journal.reference_type != reference_type:
        return False
    if journal.reference_id != reference_id:
        return False

    stored = sorted(
        (entry.account_id, entry.direction, entry.amount)
        for entry in LedgerEntry.objects.filter(transaction=journal)
    )
    incoming = sorted((line.account.pk, line.direction, line.amount) for line in lines)
    return stored == incoming


def _conflicting_key(idempotency_key: str) -> ServiceError:
    logger.error(
        "Idempotency key %s was reused for a different operation", idempotency_key
    )
    return ServiceError(
        "A ledger invariant was violated",
        500,
        code=ErrorCode.LEDGER_INVARIANT_VIOLATED,
    )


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
    and writes nothing, which is what makes a retried credit safe. Reusing a key
    for a *different* operation is refused rather than answered with the earlier
    row — see `_matches_existing`.

    ## Why the balance is checked here

    This is the only function that writes a ledger entry, so it is the only place
    a debit cannot bypass. Enforcing "a user's available balance never goes
    negative" in each caller was the earlier design, and it held for withdrawals
    only: `hold_for_quest` read the balance outside any transaction and debited
    without a lock, so two simultaneous holds each saw the full balance and the
    wallet went negative. A guard in one caller cannot cover the next caller
    someone writes; a guard here covers all of them.

    The check is deliberately narrow. It applies to `USER_AVAILABLE` accounts
    only: `EXTERNAL_GATEWAY` is a contra account that is negative by design
    (every top-up debits it), and `PLATFORM_COMMISSION` is revenue. A blanket
    "no account may go negative" would refuse every top-up.

    ## Locking

    Every `USER_AVAILABLE` account the posting touches is locked, credited as
    well as debited, in ascending primary-key order. Credited accounts are locked
    too because a concurrent debit computes its own balance from these same rows:
    without the lock on the credited side, a debit could read a balance that is
    about to change and then validate against a stale figure.

    The order matters because two postings touching overlapping accounts in
    opposite orders would deadlock. Sorting by primary key gives every caller the
    same order.

    **That guarantee is conditional, and the condition is on the caller.** It
    holds between postings that take no account lock of their own first. A caller
    that already holds one of the accounts — `request_withdrawal` locks the
    user's available account before reserving — hands `post()` a transaction
    that is part-way through a sequence this function cannot see, and two such
    callers in conflicting orders can still deadlock. Demonstrated, not
    theorised: pre-holding one account per thread and posting over the pair
    produces "deadlock detected" even with the ordering in place.

    No caller is exposed today, because the only one that pre-holds
    (`request_withdrawal`) posts over a single `USER_AVAILABLE` account, and a
    single-account posting cannot deadlock against another. A future caller that
    pre-holds *and* posts over two user accounts would need to take its locks in
    the same ascending order.
    """
    existing = LedgerTransaction.objects.filter(idempotency_key=idempotency_key).first()

    lines = list(entries)
    if not lines:
        logger.error("Empty ledger transaction %s", idempotency_key)
        raise ServiceError(
            "A ledger invariant was violated",
            500,
            code=ErrorCode.LEDGER_INVARIANT_VIOLATED,
        )

    if existing is not None:
        # The fast path, before any lock is taken: a retry that already landed is
        # the common case, and it should not pay for locking.
        if not _matches_existing(
            existing,
            event_type=event_type,
            reference_type=reference_type,
            reference_id=reference_id,
            lines=lines,
        ):
            raise _conflicting_key(idempotency_key)
        return existing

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
        # Lock every USER_AVAILABLE account this posting touches, debited or
        # credited, in ascending primary-key order.
        touched = {
            line.account.pk: line.account
            for line in lines
            if line.account.account_type == AccountType.USER_AVAILABLE
        }
        locked: dict[uuid.UUID, LedgerAccount] = {}
        if touched:
            for account in (
                LedgerAccount.objects.select_for_update()
                .filter(pk__in=list(touched))
                .order_by("pk")
            ):
                locked[account.pk] = account
            missing = set(touched) - set(locked)
            if missing:
                # A posting naming an account that is not in the database is a
                # caller bug — an unsaved instance, or one that was rolled back.
                # Without this the balance lookup below would raise `KeyError`,
                # which says nothing about what went wrong.
                logger.error(
                    "Posting %s names %s account(s) that do not exist: %s",
                    idempotency_key,
                    len(missing),
                    sorted(str(pk) for pk in missing),
                )
                raise ServiceError(
                    "A ledger invariant was violated",
                    500,
                    code=ErrorCode.LEDGER_INVARIANT_VIOLATED,
                )

        # Re-check under the locks. The fast path above is a read outside this
        # transaction, so two callers can both pass it; whichever arrives second
        # finds the winner's row here and returns it instead of inserting.
        raced = LedgerTransaction.objects.filter(
            idempotency_key=idempotency_key
        ).first()
        if raced is not None:
            if not _matches_existing(
                raced,
                event_type=event_type,
                reference_type=reference_type,
                reference_id=reference_id,
                lines=lines,
            ):
                raise _conflicting_key(idempotency_key)
            return raced

        # The balance is read only now, with the accounts held.
        deltas: dict[uuid.UUID, Decimal] = {}
        for line in lines:
            if line.account.account_type != AccountType.USER_AVAILABLE:
                continue
            sign = -1 if line.direction == EntryDirection.DEBIT else 1
            deltas[line.account.pk] = deltas.get(line.account.pk, ZERO) + (
                sign * line.amount
            )

        for account_id, delta in deltas.items():
            if delta >= ZERO:
                # A net credit cannot take an account below zero.
                continue
            available = balance_for(locked[account_id]).available
            if available + delta < ZERO:
                logger.error(
                    "Posting %s would take account %s to %s, from %s",
                    idempotency_key,
                    locked[account_id].code,
                    available + delta,
                    available,
                )
                raise ServiceError(
                    "The available balance does not cover this transaction",
                    402,
                    code=ErrorCode.INSUFFICIENT_BALANCE,
                )

        try:
            # A savepoint, so a lost race can be recovered from without the
            # outer transaction having been aborted by the failed statement.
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
        except IntegrityError as exc:
            # Which constraint fired is not in the exception, so the key is what
            # decides. If no transaction carries it, this was not a lost race —
            # a CHECK or foreign-key violation, say — and the original error is
            # the useful one.
            winner = LedgerTransaction.objects.filter(
                idempotency_key=idempotency_key
            ).first()
            if winner is None:
                raise
            if not _matches_existing(
                winner,
                event_type=event_type,
                reference_type=reference_type,
                reference_id=reference_id,
                lines=lines,
            ):
                raise _conflicting_key(idempotency_key) from exc
            return winner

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
