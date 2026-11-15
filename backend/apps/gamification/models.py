"""XP as events, not a counter.

`User.experience` is a projection of the rows here, the same way `wallet` derives
balances from ledger entries and `verification_status` follows the newest
submission. Two sources of truth for "how much XP has this account earned" is how
they disagree, and the leaderboard is exactly the read that would expose the
disagreement: it sums events in a time window, which a stored total cannot answer
at all.
"""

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
    # Nullable because not every award will come from a quest forever; today all
    # of them do.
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
            # One award per quest per reason. This is what makes the award
            # idempotent: a retried confirmation, or the auto-release sweep
            # racing the Quest Giver, cannot pay XP twice.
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
        # `user_id` is the raw column: pyright's django-stubs does not model
        # `<fk>_id`, and reading `self.user` here would query in `__str__`.
        return f"{self.user_id} +{self.amount} ({self.reason})"  # type: ignore[attr-defined]
