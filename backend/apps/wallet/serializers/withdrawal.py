"""One withdrawal, as the client sees it."""

import uuid
from typing import Any

from django.conf import settings
from django.utils import timezone

from apps.wallet.models import Withdrawal
from apps.wallet.serializers.bank_account import mask_account_number


def _fk_id(instance: Any, attribute: str) -> str | None:
    """A foreign key's id without fetching the related row."""
    value = getattr(instance, attribute, None)
    return str(value) if value else None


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


def admin_withdrawal_payload(
    withdrawal: Withdrawal, *, ledger_transaction_id: uuid.UUID | None
) -> dict[str, Any]:
    """One withdrawal in the reconciliation queue.

    An explicit allowlist, not `withdrawal_payload` plus extras. The queue is
    read by an operator deciding whether a payout happened, so it needs the
    destination and the gateway's identifiers; it does not need anything the
    owner's own view withholds for the owner's sake, and it must not carry
    provider material.

    Deliberately absent:

    - the full account number. Last four digits only, exactly as the owner sees
      it: an operator matching a bank statement needs the tail, and a listing
      that carried the whole number would be a scrape target in one request.
    - any raw gateway payload, signature, or credential. None is stored, and
      nothing here would surface it if it were.
    - `fee` and `total_debited`. The bank paid `amount`; the fee is the
      platform's own commission and has no bearing on reconciling the payout.

    `external_id` is this platform's own reference and is the provider's
    idempotency key. When it equals `provider_ref`, no payout id was ever
    learned — the create call timed out or answered ambiguously — which is the
    fact an operator needs before replaying, because on such a row the replay is
    the request that would *create* the payout.

    `age_minutes` is derived from `created_at`, clamped at zero so a clock skew
    cannot report a withdrawal as having been requested in the future.

    The reconciliation block is present on every row and null on rows no person
    decided, so a client renders "not reconciled" from an absent value rather
    than from a missing key. `reconciled_by` is a username, not an id: an operator
    reading the queue wants the colleague's name.
    """
    age = (timezone.now() - withdrawal.created_at).total_seconds() / 60
    return {
        "id": str(withdrawal.id),
        "amount": str(withdrawal.amount),
        "refundable": str(withdrawal.total_debited),
        "status": withdrawal.status,
        "provider_ref": withdrawal.provider_ref,
        "external_id": withdrawal.external_id,
        "bank_code": withdrawal.bank_code,
        "account_number": mask_account_number(withdrawal.account_number),
        "account_holder_name": withdrawal.account_holder_name,
        "failure_code": withdrawal.failure_code or None,
        "created_at": withdrawal.created_at.isoformat(),
        "settled_at": (
            withdrawal.settled_at.isoformat() if withdrawal.settled_at else None
        ),
        "age_minutes": max(0, int(age)),
        "ledger_transaction_id": (
            str(ledger_transaction_id) if ledger_transaction_id else None
        ),
        # `select_related("reconciled_by")` on the queue's queryset makes this
        # free; without it this is a query per reconciled row.
        "reconciliation": (
            {
                "reconciled_at": withdrawal.reconciled_at.isoformat(),
                "reconciled_by": withdrawal.reconciled_by.username,
                "provider_reference": withdrawal.reconciliation_reference or None,
                "note": withdrawal.reconciliation_note or None,
            }
            if withdrawal.reconciled_at is not None
            and withdrawal.reconciled_by is not None
            else None
        ),
        # `select_related("user")` on the queue's queryset makes this free.
        "owner": {
            # `getattr` for the same reason as `withdrawal_payload`: Django
            # provides `<fk>_id`, django-stubs does not declare it.
            "id": _fk_id(withdrawal, "user_id"),
            "username": withdrawal.user.username,
        },
    }
