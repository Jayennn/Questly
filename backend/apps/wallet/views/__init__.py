"""HTTP surface for the wallet.

One module per resource, re-exported here because `apps.wallet.urls` and any
caller refer to `views.<name>`. Views stay thin: they authenticate, hand the
request to a service or a selector, and translate a `ServiceError` into the error
envelope. No view makes a decision about money.
"""

from .bank_account import bank_account_detail, bank_accounts
from .topup import create_top_up, simulate_top_up, top_up_detail, top_up_webhook
from .wallet import index, transactions
from .withdrawal import (
    create_withdrawal,
    simulate_withdrawal,
    withdrawal_detail,
    withdrawal_webhook,
)

__all__ = [
    "bank_account_detail",
    "bank_accounts",
    "create_top_up",
    "create_withdrawal",
    "index",
    "simulate_top_up",
    "simulate_withdrawal",
    "top_up_detail",
    "top_up_webhook",
    "transactions",
    "withdrawal_detail",
    "withdrawal_webhook",
]
