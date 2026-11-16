"""Reads: the queries a client asks for, separated from the writes.

AGENTS.md draws the line this package exists to hold — services mutate, selectors
read — and names `get_user_bank_accounts()` as the canonical shape: a query scoped
to the authenticated user, returning what that user is allowed to see.

Every selector here answers two questions in one place:

- **What** — the rows, in the order a screen needs them.
- **Whose** — the ownership filter, so no caller can forget it. A read that takes
  a `user` and filters by it is a read that cannot leak another account's rows.

`read_wallet` and `read_statement` deliberately stay in
`apps.wallet.services.statement`: they are not queries but a computation over two
service-layer balances (the ledger's, and escrow's held funds), and moving them
here would make this package import the services that read through it.

Not every ORM call belongs here. `account_for(user)` resolves one ledger account
and is a primitive the services share, not a client-facing read.
"""

from .bank_account import get_user_bank_account, get_user_bank_accounts
from .topup import get_recent_top_ups, get_top_up
from .withdrawal import (
    AdminWithdrawalPage,
    AdminWithdrawalRow,
    WithdrawalPage,
    get_withdrawal,
    list_withdrawals,
    list_withdrawals_for_admin,
)

__all__ = [
    "AdminWithdrawalPage",
    "AdminWithdrawalRow",
    "WithdrawalPage",
    "get_recent_top_ups",
    "get_top_up",
    "get_user_bank_account",
    "get_user_bank_accounts",
    "get_withdrawal",
    "list_withdrawals",
    "list_withdrawals_for_admin",
]
