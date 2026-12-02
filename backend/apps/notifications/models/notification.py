"""The notification row, and the device a push can reach.

Two rules shape the model:

- **The row is the record; the push is an optimisation.** A notification is
  written in the caller's transaction, so a rolled-back transition leaves none
  behind, and a push that fails never fails the request that produced it
  (contract §16.2). That is why dispatch happens on `transaction.on_commit`.
- **`payload` holds identifiers and display strings only.** Never a KTP
  reference, a precise coordinate, a bank account number, or a chat body
  (contract §16.1). The emitters are the gate, and this docstring is the rule
  they are held to.
"""

import uuid

from django.db import models
from django.db.models import Q
from django.db.models.expressions import RawSQL

from apps.notifications.enums import NotificationType, PushPlatform
from apps.users.models import User

# The PostgreSQL sequence `seq` is drawn from.
#
# A notification's `seq` is its polling watermark and the total-order key a
# cursor pages on (contract §3.10, §3.10.1). It is deliberately **not** the
# primary key: the API identifies a notification by UUID, and `seq` must be a
# monotonic integer. `bigserial` semantics without moving the primary key is a
# sequence plus a column default, which is what `db_default` expresses.
SEQ_SEQUENCE = "notifications_notification_seq"


class Notification(models.Model):
    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    type = models.CharField(max_length=32, choices=NotificationType.choices)
    # A small object of ids and display strings. `default=dict` rather than null,
    # so a client never has to distinguish "no payload" from "empty payload".
    payload = models.JSONField(default=dict)
    # Null means unread. There is no boolean beside it: two fields for one fact
    # is two things to keep in step, and the contract exposes `read_at` only.
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    seq = models.BigIntegerField(
        unique=True,
        editable=False,
        db_default=RawSQL(f"nextval('{SEQ_SEQUENCE}')", ()),
        help_text="Monotonic per table; the polling watermark and cursor key.",
    )

    class Meta:
        ordering = ("-seq",)
        indexes = [
            # The inbox: one recipient's notifications, newest first.
            models.Index(
                fields=["recipient", "-seq"],
                name="notification_recipient_seq",
            ),
            # The unread badge. Partial, because an unread count is the only
            # query that wants this subset and the whole column is the bigger
            # one.
            models.Index(
                fields=["recipient"],
                name="notification_unread",
                condition=Q(read_at__isnull=True),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.type} for {self.recipient_id}"  # type: ignore[attr-defined]


class PushDevice(models.Model):
    """One phone Expo Push can reach, and the account it belongs to.

    The token is unique across the platform, not per user: a shared or
    second-hand phone is the same physical device, and two rows for one token
    would deliver one account's notifications to another (contract §16.6). The
    registration path therefore reassigns an existing row rather than inserting
    a second one.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="push_devices",
    )
    expo_push_token = models.CharField(max_length=128, unique=True)
    platform = models.CharField(max_length=8, choices=PushPlatform.choices)
    # Refreshed on every registration, so a stale row is recognisable without a
    # second table.
    last_seen_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-last_seen_at", "id")
        indexes = [
            models.Index(fields=["user", "-last_seen_at"], name="device_user_seen"),
        ]

    def __str__(self) -> str:
        # The token is a delivery address, not a secret, but a log line is a copy
        # of it — the tail is enough to tell two devices apart.
        return f"{self.platform} …{self.expo_push_token[-6:]}"
