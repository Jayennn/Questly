"""The caller's wallet: balance and statement."""

import uuid
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import QuerySet

from apps.users.models import User
from apps.wallet.models import LedgerEntry, signed_amount
from apps.wallet.services.escrow import held_balance
from apps.wallet.services.ledger import Balance, account_for, wallet_balance
from config.errors import ErrorCode, ServiceError

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


@dataclass(frozen=True)
class StatementRow:
    seq: int
    transaction_id: uuid.UUID
    event_type: str
    direction: str
    amount: Decimal
    signed_amount: Decimal
    balance_after: Decimal
    created_at: str


@dataclass(frozen=True)
class Statement:
    rows: list[StatementRow]
    total: int
    page: int
    page_size: int


def read_wallet(user: User) -> Balance:
    """The caller's balance, with held funds filled in from escrow.

    `balance_for` reports held as zero because an account does not know about
    escrow; the wallet does, so the two are combined here rather than making the
    ledger aware of quests.
    """
    available = wallet_balance(user)
    held = held_balance(user)

    return Balance(
        available=available.available,
        held=held,
        entry_count=available.entry_count,
        from_seq=available.from_seq,
        to_seq=available.to_seq,
    )


def read_statement(
    user: User,
    params: dict[str, object],
) -> Statement:
    """The ledger entries behind the balance, newest first.

    Each row carries `balance_after`, computed by replaying the entries up to and
    including it. That is what makes the statement reconcilable by eye: a reader
    can check that the last row equals the reported balance.
    """
    account = account_for(user)

    page = _positive_int(params.get("page"), "page", 1)
    page_size = min(
        _positive_int(params.get("page_size"), "page_size", DEFAULT_PAGE_SIZE),
        MAX_PAGE_SIZE,
    )

    # Queried through LedgerEntry: django-stubs cannot see the reverse
    # accessor declared on the other side of the foreign key.
    queryset: QuerySet[LedgerEntry] = LedgerEntry.objects.filter(
        account=account
    ).select_related("transaction")
    total = queryset.count()

    # Newest first for reading, but the running balance needs the oldest first,
    # so the page is built from a forward replay and then reversed.
    #
    # The replay loads every entry for this account. That is fine at the scale of
    # a statement a person reads (hundreds of rows) and wrong for an account with
    # millions: the fix is a SQL window function over `seq`, which this becomes
    # when a real account exists to justify it.
    oldest_first = list(queryset.order_by("id"))
    running = Decimal("0.00")
    balance_after: dict[int, Decimal] = {}
    for entry in oldest_first:
        running += signed_amount(entry.direction, entry.amount)
        balance_after[entry.seq] = running

    newest_first = list(reversed(oldest_first))
    start = (page - 1) * page_size
    window = newest_first[start : start + page_size]

    if page > 1 and not window:
        raise ServiceError("Page out of range", 404, code=ErrorCode.PAGE_OUT_OF_RANGE)

    return Statement(
        rows=[
            StatementRow(
                seq=entry.seq,
                transaction_id=entry.transaction.id,
                event_type=entry.transaction.event_type,
                direction=entry.direction,
                amount=entry.amount,
                signed_amount=signed_amount(entry.direction, entry.amount),
                balance_after=balance_after[entry.seq],
                created_at=entry.created_at.isoformat(),
            )
            for entry in window
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def _positive_int(raw: object, field: str, default: int) -> int:
    if raw is None or raw == "":
        return default
    try:
        value = int(str(raw))
    except (TypeError, ValueError):
        raise ServiceError(
            "Invalid query parameters",
            400,
            {field: ["must be an integer"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        ) from None
    if value < 1:
        raise ServiceError(
            "Invalid query parameters",
            400,
            {field: ["must be at least 1"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )
    return value
