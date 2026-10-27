"""Shared ledger conservation assertions for the escrow test suite.

Multiple escrow test modules post journals and verify that total credits equal
total debits across the entire ledger table. Keeping those helpers in one
module avoids duplicating the conservation query across test files.
"""

from __future__ import annotations

from django.db.models import Sum

from apps.wallet.models import Direction, LedgerEntry


def total_credits() -> int:
    """Return the sum of every credit entry in the ledger across all accounts."""
    return (
        LedgerEntry.objects.filter(direction=Direction.CREDIT).aggregate(total=Sum("amount"))[
            "total"
        ]
        or 0
    )


def total_debits() -> int:
    """Return the sum of every debit entry in the ledger across all accounts."""
    return (
        LedgerEntry.objects.filter(direction=Direction.DEBIT).aggregate(total=Sum("amount"))[
            "total"
        ]
        or 0
    )


def assert_money_is_conserved() -> None:
    """Assert that total credits equal total debits across the entire ledger."""
    assert total_credits() == total_debits()
