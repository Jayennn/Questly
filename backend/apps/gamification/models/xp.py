"""One award of XP, and the constraints that keep the history honest."""

import uuid

from django.db import models
from django.db.models import Q

from apps.gamification.enums import XpReason
from apps.quests.models import Quest
from apps.users.models import User


class XpTransaction(models.Model):
    """One award of XP to one account.

    Amounts are positive and XP is never removed, so a level cannot fall
    (FR-030). A reversal would need its own reason and its own row rather than a
    negative amount, because a negative award is indistinguishable from a bug
    when reading the history.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="xp_transactions",
    )
    amount = models.PositiveSmallIntegerField()
    reason = models.CharField(max_length=32, choices=XpReason.choices)
    quest = models.ForeignKey(
        Quest,
        on_delete=models.PROTECT,
        related_name="xp_transactions",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "id")
        constraints = [
            models.UniqueConstraint(
                fields=["user", "quest", "reason"],
                condition=Q(quest__isnull=False),
                name="one_xp_award_per_quest_and_reason",
            ),
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="xp_transaction_amount_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} +{self.amount} ({self.reason})"  # type: ignore[attr-defined]
