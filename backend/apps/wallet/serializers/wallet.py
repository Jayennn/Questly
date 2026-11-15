"""The balance, and the QR a payer scans."""

import base64
from io import BytesIO
from typing import Any

import segno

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


def qr_data_uri(qr_string: str) -> str:
    """Render a QR payload as a PNG data URI.

    Rendered here rather than on the device so the app needs no native QR
    dependency, the same image works on web, and the code a user scans is the one
    the server holds. A PNG rather than SVG because every image view supports it.

    `scale` and `border` follow the QRIS convention of a quiet zone around the
    symbol: a code drawn flush to its edge is one a scanner can fail to lock on to.
    """
    buffer = BytesIO()
    segno.make(qr_string, error="m").save(buffer, kind="png", scale=6, border=2)
    encoded = base64.b64encode(buffer.getvalue()).decode()
    return f"data:image/png;base64,{encoded}"
