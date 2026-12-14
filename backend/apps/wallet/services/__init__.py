"""Wallet use cases: the writes.

Reads live in `apps.wallet.selectors`, per AGENTS.md's split. `read_wallet` and
`read_statement` stay here because they are a computation over the ledger balance
and escrow's held funds rather than a query, and moving them would make the
selectors import the services that read through them.
"""

from apps.wallet.enums import SUPPORTED_BANKS

from .bank_accounts import add as add_bank_account
from .bank_accounts import delete as delete_bank_account
from .bank_accounts import set_default as set_default_bank_account
from .escrow import (
    COMMISSION_ACCOUNT_CODE,
    Release,
    commission_account,
    escrow_account,
    global_sum,
    held_balance,
    hold_for_quest,
    refund_escrow,
    release_escrow,
    split_commission,
)
from .ledger import (
    EXTERNAL_GATEWAY_CODE,
    Balance,
    Entry,
    account_for,
    balance_for,
    credit,
    external_account,
    post,
    wallet_balance,
    wallet_for,
)
from .statement import Statement, StatementRow, read_statement, read_wallet
from .topup import (
    apply_callback,
    create_top_up,
    expire,
    find_for_callback,
    settle,
    simulate_payment,
)
from .withdrawals import (
    apply_callback as apply_withdrawal_callback,
)
from .withdrawals import (
    fail as fail_withdrawal,
)
from .withdrawals import (
    find_for_callback as find_withdrawal_for_callback,
)
from .withdrawals import (
    reconcile_withdrawal,
    request_withdrawal,
    simulate_payout,
)
from .withdrawals import (
    settle as settle_withdrawal,
)

__all__ = [
    "COMMISSION_ACCOUNT_CODE",
    "EXTERNAL_GATEWAY_CODE",
    "SUPPORTED_BANKS",
    "Balance",
    "Entry",
    "Release",
    "Statement",
    "StatementRow",
    "account_for",
    "add_bank_account",
    "apply_callback",
    "apply_withdrawal_callback",
    "balance_for",
    "commission_account",
    "create_top_up",
    "credit",
    "delete_bank_account",
    "escrow_account",
    "expire",
    "external_account",
    "fail_withdrawal",
    "find_for_callback",
    "find_withdrawal_for_callback",
    "global_sum",
    "held_balance",
    "hold_for_quest",
    "post",
    "read_statement",
    "read_wallet",
    "reconcile_withdrawal",
    "refund_escrow",
    "release_escrow",
    "request_withdrawal",
    "set_default_bank_account",
    "settle",
    "settle_withdrawal",
    "simulate_payment",
    "simulate_payout",
    "split_commission",
    "wallet_balance",
    "wallet_for",
]
