"""Money in, through the payment gateway.

The row exists before the money does. `pending` is the state of an invoice the
user may or may not pay; the balance changes only when a callback says `paid`.
"""

import uuid

from django.db import models
from django.db.models import Q

from apps.users.models import User
from apps.wallet.enums import TopUpStatus


class TopUp(models.Model):
    """One attempt to put money into a wallet through the payment gateway.

    The row exists before the money does. `pending` is the state of an invoice
    the user may or may not pay; the balance changes only when a callback says
    `paid`.

    `provider_ref` is the gateway's own id for the payment request, unique, and
    is the idempotency key of the credit it produces. That is what makes a retried
    callback safe: Xendit retries a webhook up to six times, and the second
    delivery must not add the money again.

    `amount` is what the user asked for; `paid_amount` is what the gateway says
    arrived. They are separate because they can differ — a channel fee, a partial
    payment — and the wallet must be credited with what actually settled.

    `qr_string` is the payload the QR encodes. It is stored rather than fetched on
    demand so a user who reopens the screen sees the same code they were paying,
    not a new one.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="top_ups",
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(
        max_length=16,
        choices=TopUpStatus.choices,
        default=TopUpStatus.PENDING,
    )

    provider = models.CharField(max_length=32, default="xendit")
    provider_ref = models.CharField(max_length=128, unique=True)
    external_id = models.CharField(max_length=128, unique=True)

    # The payment instrument, not a link to one: for QRIS this is the payload the
    # code encodes, so the app can draw it on our own screen instead of sending
    # the payer to a page Xendit hosts.
    qr_string = models.TextField(blank=True)
    channel_code = models.CharField(max_length=32, blank=True)

    paid_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_method = models.CharField(max_length=64, blank=True)
    payment_channel = models.CharField(max_length=64, blank=True)

    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["status"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="top_up_amount_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"TopUp({self.external_id} {self.status} {self.amount})"
