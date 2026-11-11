"""Wallet response shapes.

Balances are strings, not numbers: a JSON float would make a rupiah amount
depend on floating-point rounding, and a client that adds two of them can
disagree with the ledger.
"""

from typing import Any

from apps.wallet.models import TopUp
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


def top_up_payload(top_up: TopUp) -> dict[str, Any]:
    """One top-up, as the client sees it.

    `checkout_url` is the gateway's hosted page: the client opens it rather than
    rendering a payment form, so the card and e-wallet details never pass through
    this application.
    """
    return {
        "id": str(top_up.id),
        "amount": str(top_up.amount),
        "status": top_up.status,
        "provider": top_up.provider,
        "checkout_url": top_up.checkout_url,
        "expires_at": top_up.expires_at.isoformat() if top_up.expires_at else None,
        "paid_amount": (
            str(top_up.paid_amount) if top_up.paid_amount is not None else None
        ),
        "paid_at": top_up.paid_at.isoformat() if top_up.paid_at else None,
        "payment_method": top_up.payment_method or None,
        "payment_channel": top_up.payment_channel or None,
        "created_at": top_up.created_at.isoformat(),
    }
