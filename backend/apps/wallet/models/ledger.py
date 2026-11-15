"""The journal: one transaction per business event, and its entries.

Entries are the only place money exists. A balance is a query, not a column.
"""

import uuid
from decimal import Decimal

from django.db import models
from django.db.models import Q

from apps.wallet.enums import EntryDirection, EventType


class LedgerTransaction(models.Model):
    """The journal header for one business event.

    `idempotency_key` is unique and is what makes a retry safe: the key names the
    event, not the request, so the second attempt finds the first and does
    nothing.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_type = models.CharField(max_length=32, choices=EventType.choices)
    reference_type = models.CharField(max_length=32, blank=True)
    reference_id = models.UUIDField(null=True, blank=True)
    idempotency_key = models.CharField(max_length=255, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "id")

    def __str__(self) -> str:
        return f"{self.event_type} {self.idempotency_key}"


class LedgerEntry(models.Model):
    """One line of a transaction.

    The primary key is an auto-increment integer, and it *is* the ledger
    watermark: monotonic, gap-free enough to page by, and never reused. A client
    can say "everything after 1042" without relying on timestamps that collide.

    Entries are append-only and never addressed by an external client, so a
    bigint key is the right shape here even though the rest of the schema uses
    UUIDs.
    """

    objects = models.Manager()

    id = models.BigAutoField(primary_key=True)
    transaction = models.ForeignKey(
        LedgerTransaction,
        on_delete=models.PROTECT,
        related_name="entries",
    )
    account = models.ForeignKey(
        "wallet.LedgerAccount",
        on_delete=models.PROTECT,
        related_name="entries",
    )
    direction = models.CharField(max_length=8, choices=EntryDirection.choices)
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        help_text="Always positive; the direction carries the sign.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("id",)
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="ledger_entry_amount_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.direction} {self.amount} {self.account.code}"

    @property
    def seq(self) -> int:
        """The watermark, which is the primary key."""
        return self.id


def signed_amount(direction: str, amount: Decimal) -> Decimal:
    """A credit adds to a balance, a debit subtracts from it.

    The convention is fixed here rather than in each query: `USER_AVAILABLE` is
    credited when money arrives and debited when it leaves, so a balance is the
    sum of signed amounts and nothing else has to know the sign rule.
    """
    return amount if direction == EntryDirection.CREDIT else -amount
