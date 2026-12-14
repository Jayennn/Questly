"""HTTP surface for the wallet.

One module per resource, plus `admin.py` for the surfaces only an Admin reaches,
re-exported here because `apps.wallet.urls` and any caller refer to
`views.<name>`. Views stay thin: they authenticate, hand the request to a service
or a selector, and translate a `ServiceError` into the error envelope. No view
makes a decision about money.
"""

from .admin import reconcile as admin_reconcile_withdrawal
from .admin import withdrawals as admin_withdrawals
from .bank_account import (
    bank_account_default,
    bank_account_detail,
    bank_accounts,
    banks,
)
from .topup import create_top_up, simulate_top_up, top_up_detail, top_up_webhook
from .wallet import index, transactions
from .withdrawal import (
    simulate_withdrawal,
    withdrawal_detail,
    withdrawal_webhook,
    withdrawals,
)

__all__ = [
    "admin_reconcile_withdrawal",
    "admin_withdrawals",
    "bank_account_default",
    "bank_account_detail",
    "bank_accounts",
    "banks",
    "create_top_up",
    "index",
    "simulate_top_up",
    "simulate_withdrawal",
    "top_up_detail",
    "top_up_webhook",
    "transactions",
    "withdrawal_detail",
    "withdrawal_webhook",
    "withdrawals",
]
