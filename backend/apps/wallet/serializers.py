"""Wallet response shapes.

Balances are strings, not numbers: a JSON float would make a rupiah amount
depend on floating-point rounding, and a client that adds two of them can
disagree with the ledger.
"""

from typing import Any

from apps.wallet.services.ledger import Balance


def wallet_payload(balance: Balance) -> dict[str, Any]:
    return {
        "currency": "IDR",
        "available_balance": str(balance.available),
        # Held funds arrive with escrow. Present now so a client does not have to
        # change shape when they do.
        "held_balance": str(balance.held),
        "total_balance": str(balance.available + balance.held),
        "ledger_range": {
            "from_seq": balance.from_seq,
            "to_seq": balance.to_seq,
            "entry_count": balance.entry_count,
        },
    }
