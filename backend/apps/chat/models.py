import uuid

from django.db import models

from apps.quests.models import QuestApplication
from apps.users.models import User


class Conversation(models.Model):
    """The quest and the two participants are fixed by one assignment."""

    objects = models.Manager()
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assignment = models.OneToOneField(QuestApplication, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    assignment_outcome = models.CharField(max_length=32, blank=True)
    latest_seq = models.PositiveBigIntegerField(default=0)

    def __str__(self) -> str:
        return f"Conversation {self.pk}"


class Message(models.Model):
    objects = models.Manager()
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages"
    )
    sender = models.ForeignKey(User, on_delete=models.PROTECT)
    body = models.CharField(max_length=1000, blank=True)
    object_key = models.CharField(max_length=255, blank=True)
    moderation_status = models.CharField(max_length=16, default="approved")
    moderation_engine = models.CharField(max_length=48)
    seq = models.PositiveBigIntegerField()
    updated_seq = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    client_id = models.UUIDField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["conversation", "seq"], name="chat_position"
            ),
            models.UniqueConstraint(
                fields=["conversation", "updated_seq"], name="chat_change"
            ),
            models.UniqueConstraint(
                fields=["conversation", "sender", "client_id"],
                name="chat_client_message",
            ),
            models.CheckConstraint(
                condition=models.Q(updated_seq__gte=models.F("seq")),
                name="chat_change_after_send",
            ),
        ]

    def __str__(self) -> str:
        return f"Message {self.pk}"
