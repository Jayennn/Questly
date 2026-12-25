"""The log row, and the catalogue of actions it may name."""

import uuid

from django.db import models


class AuditAction(models.TextChoices):
    """Every event written to the audit log.

    The catalogue is the contract's `audit_action` (§3.12), minus the values whose
    writers do not exist in this build: `report_resolved`,
    `payment_top_up_applied`, `payment_reconciliation_required`,
    `withdrawal_submitted`, `withdrawal_reconciled` and
    `session.refresh_replay`.

    The subtraction is deliberate and it is the point of listing only these: a
    filter value with no writer returns an empty page, and an Admin reading it
    concludes the event never happened. That is the defect the contract records
    for version 1.0 in the other direction (an event written but unfilterable,
    R-17) — both make the log lie. Each value here has a writer, and each writer
    has a test.
    """

    MESSAGE_DELETED = "message_deleted"
    QUEST_DELETED = "quest_deleted"
    QUEST_DELETE_REFUSED = "quest_delete_refused"
    REPORT_FORWARDED = "report_forwarded"
    REPORT_REJECTED = "report_rejected"
    USER_SUSPENDED = "user_suspended"
    USER_BANNED = "user_banned"
    SANCTION_LIFTED = "sanction_lifted"
    VERIFICATION_APPROVED = "verification_approved"
    VERIFICATION_REJECTED = "verification_rejected"
    VERIFICATION_REVIEW_CLAIMED = "verification_review_claimed"
    VERIFICATION_EXPIRED = "verification_expired"
    KTP_DOCUMENT_VIEWED = "ktp_document_viewed"
    KTP_DOCUMENT_PURGED = "ktp_document_purged"

    ESCROW_HELD = "escrow_held"
    ESCROW_RELEASED = "escrow_released"
    TIP_SENT = "tip_sent"
    ESCROW_REFUNDED = "escrow_refunded"
    WITHDRAWAL_RESERVED = "withdrawal_reserved"
    WITHDRAWAL_SETTLED = "withdrawal_settled"
    WITHDRAWAL_FAILED = "withdrawal_failed"
    WITHDRAWAL_RECONCILED = "withdrawal_reconciled"

    ASSIGNMENT_CANCELLED = "assignment_cancelled"

    QUEST_EVIDENCE_ADDED = "quest_evidence_added"
    QUEST_EVIDENCE_REMOVED = "quest_evidence_removed"


class AuditLog(models.Model):
    """One thing an Admin — or the system acting for one — did.

    Append-only by construction: there is no update path in the service layer and
    no endpoint that writes to an existing row. That is what makes the log worth
    reading; a mutable audit trail records what someone last decided it should
    say.

    `actor` is nullable because some events have no human behind them (a sweep,
    a callback). Those rows name the system in `actor_label` instead, so "who did
    this" is never blank.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        "users.User",
        on_delete=models.PROTECT,
        related_name="audit_entries",
        null=True,
        blank=True,
    )
    actor_label = models.CharField(max_length=64, blank=True)
    action = models.CharField(max_length=40, choices=AuditAction.choices)
    object_type = models.CharField(max_length=32)
    object_id = models.UUIDField(null=True, blank=True)
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "id")
        indexes = [
            models.Index(fields=["object_type", "object_id"]),
            models.Index(fields=["action", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.action} {self.object_type} {self.object_id}"
