"""A saved destination, as the client sees it."""

from typing import Any

from apps.wallet.enums import BANK_META, WithdrawalStatus
from apps.wallet.models import BankAccount, Withdrawal


def mask_account_number(number: str) -> str:
    """Everything but the last four digits.

    The user knows which account they chose; a full account number in a response is
    a value that ends up in logs and screenshots. One function so the saved-account
    list and the payout record cannot mask differently.
    """
    return f"{'*' * (len(number) - 4)}{number[-4:]}" if len(number) > 4 else "****"


def bank_directory_payload() -> list[dict[str, Any]]:
    """The catalogue the picker renders.

    Server-side, not copied into the client, so a bank added here appears
    everywhere at once and no screen can show a stale list. Alphabetical:
    the order is presentation, and the client adds nothing to it.
    """
    return [
        {"bank_code": code, "short_name": short_name, "full_name": full_name}
        for code, (short_name, full_name) in sorted(BANK_META.items())
    ]


def bank_account_payload(account: BankAccount) -> dict[str, Any]:
    """One saved destination.

    `name_checked_by` is returned because it is the difference between two claims
    of very different strength, and a client that hides it is implying the
    stronger one. Today it is always `identity`: a comparison against the legal
    name on a reviewed KTP, not an inquiry to the bank.

    `account_number` stays masked. `account_number_full` carries the owner's
    full number for the withdrawal screen's destination confirmation; every
    response carrying it is owner-scoped, and withdrawal history keeps only the
    masked copy.
    """
    has_pending_withdrawal = Withdrawal.objects.filter(
        bank_account=account,
        status=WithdrawalStatus.PROCESSING,
    ).exists()
    return {
        "id": str(account.id),
        "bank_code": account.bank_code,
        "bank_short_name": BANK_META[account.bank_code][0],
        "bank_full_name": BANK_META[account.bank_code][1],
        "account_number": mask_account_number(account.account_number),
        "account_number_full": account.account_number,
        "account_holder_name": account.account_holder_name,
        "name_checked_by": account.name_checked_by,
        "is_default": account.is_default,
        "has_pending_withdrawal": has_pending_withdrawal,
        "created_at": account.created_at.isoformat(),
    }
