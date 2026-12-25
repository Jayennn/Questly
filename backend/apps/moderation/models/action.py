"""A decision an Admin made, and the vocabulary of decisions."""

import uuid

from django.db import models

from .report import Report


class ModerationActionType(models.TextChoices):
    """One decision an Admin made.

    A separate row from the audit log because it answers a different question: the
    audit log records what happened, this records what was decided about a report
    or an account, and it is what E-43 and E-58 list beside the thing it is about.

    The values with no writer in this build — `quest_delete_refused`,
    `report_resolved` — are omitted for the same reason the
    audit catalogue omits them: a row type nothing writes is a filter that returns
    an empty page, which reads as "this never happened".
    """

    MESSAGE_DELETED = "message_deleted"
    QUEST_DELETED = "quest_deleted"
    USER_SUSPENDED = "user_suspended"
    USER_BANNED = "user_banned"
    SANCTION_LIFTED = "sanction_lifted"
    REPORT_FORWARDED = "report_forwarded"
    REPORT_REJECTED = "report_rejected"
    VERIFICATION_APPROVED = "verification_approved"
    VERIFICATION_REJECTED = "verification_rejected"


class ModerationAction(models.Model):
    """A decision, and the report it resolved if any.

    `report` is nullable because an Admin may act on their own observation — the
    contract is explicit that a decision without a report is allowed and resolves
    none. That nullability is what lets a forwarded report stay `forwarded` until
    somebody names it.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    admin = models.ForeignKey(
        "users.User",
        on_delete=models.PROTECT,
        related_name="moderation_actions",
    )
    report = models.ForeignKey(
        Report,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="moderation_actions",
    )
    action = models.CharField(max_length=32, choices=ModerationActionType.choices)
    # What the decision was about. Kept on the row rather than derived through
    # the report, because an action taken without a report has nothing to derive
    # it from. 32 rather than 16: a verification decision names
    # `user_verification`, which is longer than any report target type.
    target_type = models.CharField(max_length=32, blank=True)
    target_id = models.UUIDField(null=True, blank=True)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "id")
        indexes = [
            models.Index(fields=["target_type", "target_id"]),
            models.Index(fields=["action", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.action} {self.target_type}:{self.target_id}"
