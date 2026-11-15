"""Wallet response shapes.

Balances are strings, not numbers: a JSON float would make a rupiah amount
depend on floating-point rounding, and a client that adds two of them can
disagree with the ledger.
"""

import base64
from io import BytesIO
from typing import Any

import segno
from django.conf import settings

from apps.wallet.enums import TopUpStatus
from apps.wallet.models import BankAccount, TopUp, Withdrawal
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


def _fk_id(instance: Any, attribute: str) -> str | None:
    """A foreign key's id without fetching the related row."""
    value = getattr(instance, attribute, None)
    return str(value) if value else None


def mask_account_number(number: str) -> str:
    """Everything but the last four digits.

    The user knows which account they chose; a full account number in a response is
    a value that ends up in logs and screenshots. One function so the saved-account
    list and the payout record cannot mask differently.
    """
    return f"{'*' * (len(number) - 4)}{number[-4:]}" if len(number) > 4 else "****"


def bank_account_payload(account: BankAccount) -> dict[str, Any]:
    """One saved destination.

    `name_checked_by` is returned because it is the difference between two claims
    of very different strength, and a client that hides it is implying the
    stronger one. Today it is always `identity`: a comparison against the legal
    name on a reviewed KTP, not an inquiry to the bank.
    """
    return {
        "id": str(account.id),
        "bank_code": account.bank_code,
        "account_number": mask_account_number(account.account_number),
        "account_holder_name": account.account_holder_name,
        "name_checked_by": account.name_checked_by,
        "created_at": account.created_at.isoformat(),
    }


def withdrawal_payload(withdrawal: Withdrawal) -> dict[str, Any]:
    """One withdrawal, as the client sees it.

    `account_number` is masked to its last four digits — see
    `mask_account_number`.

    `bank_account_id` is provenance, not the source of truth: it names the saved
    account the details were copied from, and is `null` once that account is
    deleted. The copied `bank_code`, `account_number` and `account_holder_name`
    beside it are the record, and they do not change.

    `fee` and `total_debited` are both returned so the client can show what left
    the balance without recomputing a rate that may since have changed.
    """
    return {
        "id": str(withdrawal.id),
        "amount": str(withdrawal.amount),
        "fee": str(withdrawal.fee),
        "total_debited": str(withdrawal.total_debited),
        "status": withdrawal.status,
        "provider": withdrawal.provider,
        # `getattr` rather than the attribute: Django provides `<fk>_id` on the
        # instance, but django-stubs does not declare it, and reaching through
        # `withdrawal.bank_account` instead would cost a query per row.
        "bank_account_id": _fk_id(withdrawal, "bank_account_id"),
        "bank_code": withdrawal.bank_code,
        "account_number": mask_account_number(withdrawal.account_number),
        "account_holder_name": withdrawal.account_holder_name,
        "failure_code": withdrawal.failure_code or None,
        "settled_at": (
            withdrawal.settled_at.isoformat() if withdrawal.settled_at else None
        ),
        "created_at": withdrawal.created_at.isoformat(),
        # The sandbox has no domestic payout channel, so `…/simulate/` exists to
        # finish a row there. In live mode the route answers 404, so the client
        # is told not to offer it rather than learning from a failed request.
        "simulatable": settings.XENDIT_MODE == "test",
    }
