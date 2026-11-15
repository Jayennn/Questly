"""One top-up, as the client sees it."""

from typing import Any

from django.conf import settings

from apps.wallet.enums import TopUpStatus
from apps.wallet.models import TopUp
from apps.wallet.serializers.wallet import qr_data_uri


def top_up_payload(top_up: TopUp) -> dict[str, Any]:
    """One top-up, as the client sees it.

    `qr_image` is a PNG data URI the client draws directly. `qr_string` is the
    payload it encodes, returned as well so a client that has its own renderer —
    or a screenshot that needs decoding — has the source, not just the picture.

    Both are withheld once the code can no longer be scanned: a paid or expired
    top-up shown with a scannable code invites a second payment for a quest that
    already settled.

    `scannable` says whether the payload is a real QRIS code. In sandbox Xendit
    returns the literal string `some-random-qr-string`, which draws into a valid
    QR symbol that no bank app will accept — so a client that tells the user to
    scan it is telling them to do something impossible. The flag exists so the
    screen can say what is actually true.
    """
    payable = top_up.status == TopUpStatus.PENDING and bool(top_up.qr_string)
    scannable = payable and settings.XENDIT_MODE == "live"
    return {
        "id": str(top_up.id),
        "amount": str(top_up.amount),
        "status": top_up.status,
        "provider": top_up.provider,
        "channel_code": top_up.channel_code,
        "qr_string": top_up.qr_string if payable else None,
        "qr_image": qr_data_uri(top_up.qr_string) if payable else None,
        "scannable": scannable,
        "expires_at": top_up.expires_at.isoformat() if top_up.expires_at else None,
        "paid_amount": (
            str(top_up.paid_amount) if top_up.paid_amount is not None else None
        ),
        "paid_at": top_up.paid_at.isoformat() if top_up.paid_at else None,
        "payment_method": top_up.payment_method or None,
        "payment_channel": top_up.payment_channel or None,
        "created_at": top_up.created_at.isoformat(),
    }
