"""One escrow hold per quest.

The hold is the record that a quest's money is committed. Its status is what
`held_balance` and the deletion rules read, and it is deliberately a separate
table from the ledger: the ledger says where the money is, the hold says which
quest it is for and whether that quest has resolved.

The link to the quest is a real foreign key, and one-to-one, so "one hold per
quest" is a database fact rather than a convention: a hold cannot reference a
quest that was never published, and a quest cannot hold escrow twice. The
attribute is still written and read as `quest_id` by the services that create
holds, which is the same name the foreign key uses for its raw value.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.utils import timezone


class EscrowStatus(models.TextChoices):
    """Lifecycle states of a quest escrow hold."""

    HELD = "held", "Held"
    RELEASED = "released", "Released"
    REFUNDED = "refunded", "Refunded"


class EscrowHold(models.Model):
    """The money committed to one quest, and what became of it.

    A hold resolves exactly once. `held` is the only state in which money can
    move, so release and refund both take the row with `select_for_update` and
    refuse if it has already resolved — that lock is what makes a double refund
    impossible even under concurrent requests.

    `released_at` is set when the hold resolves, for a release *and* for a
    refund. The schema uses `released_at` for both terminal resolutions rather
    than inventing a second column that would leave `released_at` null on a
    refunded hold and break every reader that asks when the escrow ended.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quest = models.OneToOneField(
        "quests.Quest",
        on_delete=models.PROTECT,
        related_name="escrow_hold",
        db_column="quest_id",
    )
    # Who funded it. Kept here as well as on the ledger account so the escrow can
    # be attributed without a join, and so a hold cannot outlive its giver's
    # ledger account by accident.
    giver = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="escrow_holds"
    )
    ledger_account = models.ForeignKey(
        "wallet.LedgerAccount", on_delete=models.PROTECT, related_name="escrow_holds"
    )
    amount = models.BigIntegerField()
    status = models.CharField(
        max_length=16, choices=EscrowStatus.choices, default=EscrowStatus.HELD
    )
    held_at = models.DateTimeField(default=timezone.now)
    released_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        """Ordering, giver-status index, and resolution constraints for escrow holds."""

        ordering = ["-held_at"]
        indexes = [
            models.Index(fields=["giver", "status"], name="escrow_giver_status_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="escrow_amount_is_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=EscrowStatus.values),
                name="escrow_status_is_from_the_catalogue",
            ),
            # A hold that has resolved must say when, and a live hold must not.
            # Without this a `released` row could carry no timestamp, which is
            # what wallet and escrow responses render as the moment money moved.
            models.CheckConstraint(
                condition=(
                    models.Q(status=EscrowStatus.HELD, released_at__isnull=True)
                    | (~models.Q(status=EscrowStatus.HELD) & models.Q(released_at__isnull=False))
                ),
                name="escrow_resolution_has_a_timestamp",
            ),
        ]

    def __str__(self) -> str:
        """Format the escrow hold with its quest identifier, status, and amount."""
        return f"escrow {self.quest_id} {self.status} {self.amount}"
