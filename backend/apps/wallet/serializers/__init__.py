"""Response shapes for the wallet.

Balances are strings, not numbers: a JSON float would make a rupiah amount
depend on floating-point rounding, and a client that adds two of them can
disagree with the ledger.

One module per resource, re-exported here so a caller imports from the package
rather than from a file name it has to remember.
"""

from .bank_account import (
    bank_account_payload,
    bank_directory_payload,
    mask_account_number,
)
from .topup import top_up_payload
from .wallet import qr_data_uri, wallet_payload
from .withdrawal import admin_withdrawal_payload, withdrawal_payload

__all__ = [
    "admin_withdrawal_payload",
    "bank_account_payload",
    "bank_directory_payload",
    "mask_account_number",
    "qr_data_uri",
    "top_up_payload",
    "wallet_payload",
    "withdrawal_payload",
]
