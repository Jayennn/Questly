"""Reading one withdrawal, or a page of them.

Both listings live here rather than in a view so that the ownership filter and
the admin filters are written once, beside the query they constrain. A view that
built its own queryset could forget `filter(user=…)`, and nothing would catch it:
the serializer would happily render someone else's payout.

Ordering is always `(created_at, id)`: `created_at` follows the direction the
caller asked for, and `id` is always ascending as the tie-break. `created_at`
alone is not unique — two withdrawals created in the same microsecond would
otherwise page in an order the database is free to change between requests, and a
row could be shown twice or skipped. The tie-break does not follow the requested
direction, because the point is a fixed total order, not a second sort key.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from apps.users.models import User
from apps.wallet.enums import SUPPORTED_BANKS, WithdrawalStatus
from apps.wallet.models import LedgerTransaction, Withdrawal
from apps.wallet.params import choice, date_bounds, pagination, status_filter
from config.errors import ErrorCode, ServiceError

# The ledger transaction that committed a withdrawal's funds. `_reserve` posts
# under exactly this key, so the id is derivable without a column of its own.
_RESERVE_KEY = "withdrawal_reserve:{}"

# The contract's `sort` values, mapped onto the column this build stores. The
# parameter values are kept as the contract spells them so a client that already
# sends `requested_at` is not asked to learn a second vocabulary.
_SORT_ORDERS: dict[str, tuple[str, str]] = {
    "requested_at": ("created_at", "id"),
    "-requested_at": ("-created_at", "id"),
}


@dataclass(frozen=True)
class WithdrawalPage:
    results: list[Withdrawal]
    count: int
    page: int
    page_size: int

    @property
    def total_pages(self) -> int:
        return (self.count + self.page_size - 1) // self.page_size


@dataclass(frozen=True)
class AdminWithdrawalRow:
    withdrawal: Withdrawal
    ledger_transaction_id: uuid.UUID | None


@dataclass(frozen=True)
class AdminWithdrawalPage:
    results: list[AdminWithdrawalRow]
    count: int
    page: int
    page_size: int

    @property
    def total_pages(self) -> int:
        return (self.count + self.page_size - 1) // self.page_size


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


def list_withdrawals(user: User, params: Mapping[str, Any]) -> WithdrawalPage:
    """The caller's own withdrawals, newest first.

    The ownership filter is in the queryset, not in the serializer: a page built
    from every row and filtered afterwards would still have counted the others,
    and the `count` would disclose how many payouts other people have.
    """
    page, page_size = pagination(params)
    statuses = status_filter(params, allowed=WithdrawalStatus.values, default=())

    queryset = Withdrawal.objects.filter(user=user)
    if statuses:
        queryset = queryset.filter(status__in=statuses)

    return WithdrawalPage(
        results=_window(queryset, page=page, page_size=page_size),
        count=queryset.count(),
        page=page,
        page_size=page_size,
    )


def list_withdrawals_for_admin(params: Mapping[str, Any]) -> AdminWithdrawalPage:
    """The reconciliation queue: withdrawals an operator may have to settle.

    Defaults to `processing`, which is the only non-terminal status this build
    has. That is *not* the contract's `unknown`: `processing` covers a payout that
    was reserved, one the gateway accepted, and one whose outcome was never
    learned, and this schema does not record which. Defaulting to it puts the
    unresolved rows first, which is the queue's purpose, without claiming the
    three are one state.

    `status=` (empty) lists everything, including terminal rows, which is what an
    operator checking a specific payout by amount or date needs.
    """
    page, page_size = pagination(params)
    statuses = status_filter(
        params, allowed=WithdrawalStatus.values, default=(WithdrawalStatus.PROCESSING,)
    )

    # `reconciled_by` too: the payload names the deciding operator on every
    # reconciled row, and without this that is a query per row.
    queryset = Withdrawal.objects.select_related("user", "reconciled_by")
    if statuses:
        queryset = queryset.filter(status__in=statuses)

    bank_code = str(params.get("bank_code") or "").strip().upper()
    if bank_code:
        if bank_code not in SUPPORTED_BANKS:
            raise ServiceError(
                "Invalid filter",
                400,
                {"bank_code": [f"must be one of {sorted(SUPPORTED_BANKS)}"]},
                code=ErrorCode.INVALID_QUERY_PARAMETERS,
            )
        queryset = queryset.filter(bank_code=bank_code)

    queryset = date_bounds(
        params,
        queryset,
        field="created_at",
        from_key="requested_from",
        to_key="requested_to",
    )

    order = _SORT_ORDERS[
        choice(
            params.get("sort"),
            allowed=_SORT_ORDERS,
            field="sort",
            default="requested_at",
        )
    ]

    rows = _window(queryset, page=page, page_size=page_size, order_by=order)
    ledger_ids = _ledger_transaction_ids(rows)

    return AdminWithdrawalPage(
        results=[
            AdminWithdrawalRow(
                withdrawal=row,
                ledger_transaction_id=ledger_ids.get(row.id),
            )
            for row in rows
        ],
        count=queryset.count(),
        page=page,
        page_size=page_size,
    )


def _window(
    queryset: Any,
    *,
    page: int,
    page_size: int,
    order_by: tuple[str, ...] = ("-created_at", "id"),
) -> list[Withdrawal]:
    """One page of rows, or a `404` for a page past the end.

    A page beyond the last is not a malformed request — it is well formed and
    names rows that are not there — so it is refused as absent rather than as
    invalid, matching the statement's paging.
    """
    start = (page - 1) * page_size
    rows = list(queryset.order_by(*order_by)[start : start + page_size])
    if page > 1 and not rows:
        raise ServiceError("Page out of range", 404, code=ErrorCode.PAGE_OUT_OF_RANGE)
    return rows


def _ledger_transaction_ids(
    withdrawals: list[Withdrawal],
) -> dict[uuid.UUID, uuid.UUID]:
    """The reserve transaction per withdrawal, in one query.

    Reading `withdrawal.ledger_transaction` per row would be a query per row, and
    the queue is exactly the listing that can be long.
    """
    if not withdrawals:
        return {}
    by_key = {_RESERVE_KEY.format(row.id): row.id for row in withdrawals}
    return {
        by_key[key]: transaction_id
        for key, transaction_id in LedgerTransaction.objects.filter(
            idempotency_key__in=list(by_key)
        ).values_list("idempotency_key", "id")
    }
