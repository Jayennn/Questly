from django.db import models

from apps.users.models import User

from .quest import Quest


class Tip(models.Model):
    objects = models.Manager()

    quest = models.OneToOneField(Quest, primary_key=True, on_delete=models.PROTECT)
    giver = models.ForeignKey(User, on_delete=models.PROTECT, related_name="tips_sent")
    runner = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="tips_received"
    )
    idempotency_key = models.CharField(max_length=128)
    amount = models.PositiveBigIntegerField()
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["giver", "idempotency_key"], name="unique_giver_tip_key"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="positive_tip"
            ),
            models.CheckConstraint(
                condition=~models.Q(giver=models.F("runner")), name="distinct_tip_users"
            ),
        ]

    def __str__(self) -> str:
        return f"Tip for quest {self.pk}"
