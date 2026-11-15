"""One withdrawal, as the client sees it."""

from typing import Any

from django.conf import settings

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
