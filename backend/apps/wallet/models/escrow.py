"""The money a published quest is holding."""

import uuid

from django.db import models

from apps.wallet.enums import EscrowStatus


class EscrowHold(models.Model):
    """The money a published quest is holding.

    One per quest, enforced by the one-to-one: a second hold for the same quest
    would mean the Quest Giver was charged twice, and the constraint makes that
    impossible rather than merely unlikely.

    `amount` is copied from the quest at publication. It is not read back from
    the quest later, because the quest's `payment_amount` is editable in
    principle and the hold is a record of what was actually taken.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quest = models.OneToOneField(
        "quests.Quest",
        on_delete=models.PROTECT,
        related_name="escrow_hold",
    )
    ledger_account = models.ForeignKey(
        "wallet.LedgerAccount",
        on_delete=models.PROTECT,
        related_name="escrow_holds",
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(
        max_length=16,
        choices=EscrowStatus.choices,
        default=EscrowStatus.HELD,
    )
    held_at = models.DateTimeField(auto_now_add=True)
    released_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-held_at", "id")

    def __str__(self) -> str:
        return f"{self.quest.id} {self.status} {self.amount}"
