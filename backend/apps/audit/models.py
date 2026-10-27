"""Append-only audit records.

The append-only property is the whole point of the table: an audit trail that a
later write can edit proves nothing. It is therefore enforced in two places,
because they cover different callers:

* `save()` refuses a second write in Python, raising `ValueError`, which is the
  path an accidental edit takes and which gives a clear error instead of a
  database exception;
* a PostgreSQL trigger refuses `UPDATE` and `DELETE` at the table, which is the
  path every other caller takes — a queryset `.update()`, a `.delete()`, a data
  migration, or a psql session. `save()` alone never covered those. It raises
  `IntegrityError`, the class a unique or check violation raises, so callers do
  not need a second exception vocabulary.

The two exception types are deliberate rather than an oversight: `ValueError` is
what a programmer error should be, and `IntegrityError` is what a database
refusal is. Code that must catch "the table is immutable" catches both.

Known residuals, stated rather than implied:

* `TRUNCATE` is not blocked. A statement-level `BEFORE TRUNCATE` trigger would
  close it, but it also breaks `manage.py flush` and pytest-django's
  `transaction=True` teardown, and no ORM path issues `TRUNCATE`; the audit log
  is append-only so no endpoint updates or deletes rows, which the row trigger
  already covers.
* The trigger does not survive a table recreation (`CREATE TABLE … LIKE` plus a
  rename). A plain rename is safe — the trigger follows the table's OID — but a
  migration that recreates the table must re-install it. `audit.0003` says so,
  and a test asserts the trigger is present so a silent loss fails the suite.
* The application role owns the table, so the application could in principle
  disable its own trigger. The real hardening is a privilege split (an
  INSERT-only grant for the app role), which belongs to deployment, not here.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.db import models


class AuditAction(models.TextChoices):
    """The closed `audit_action` vocabulary for all recorded platform events.

    The union of moderation actions and financial and session actions. It is
    closed because the Admin audit log endpoint filters on `action`: a value
    outside this list produces a row the Admin audit view can never return.
    """

    # moderation_action
    QUEST_DELETED = "quest_deleted", "Quest deleted"
    QUEST_DELETE_REFUSED = "quest_delete_refused", "Quest delete refused"
    USER_SUSPENDED = "user_suspended", "User suspended"
    USER_BANNED = "user_banned", "User banned"
    SANCTION_LIFTED = "sanction_lifted", "Sanction lifted"
    REPORT_FORWARDED = "report_forwarded", "Report forwarded"
    REPORT_RESOLVED = "report_resolved", "Report resolved"
    REPORT_REJECTED = "report_rejected", "Report rejected"
    MESSAGE_DELETED = "message_deleted", "Message deleted"
    VERIFICATION_APPROVED = "verification_approved", "Verification approved"
    VERIFICATION_REJECTED = "verification_rejected", "Verification rejected"
    # financial
    ESCROW_HELD = "escrow_held", "Escrow held"
    ESCROW_RELEASED = "escrow_released", "Escrow released"
    ESCROW_REFUNDED = "escrow_refunded", "Escrow refunded"
    PAYMENT_TOP_UP_APPLIED = "payment_top_up_applied", "Payment top-up applied"
    PAYMENT_RECONCILIATION_REQUIRED = (
        "payment_reconciliation_required",
        "Payment reconciliation required",
    )
    WITHDRAWAL_RESERVED = "withdrawal_reserved", "Withdrawal reserved"
    WITHDRAWAL_SUBMITTED = "withdrawal_submitted", "Withdrawal submitted"
    WITHDRAWAL_SETTLED = "withdrawal_settled", "Withdrawal settled"
    WITHDRAWAL_FAILED = "withdrawal_failed", "Withdrawal failed"
    WITHDRAWAL_RECONCILED = "withdrawal_reconciled", "Withdrawal reconciled"
    # assignment and identity
    ASSIGNMENT_CANCELLED = "assignment_cancelled", "Assignment cancelled"
    KTP_DOCUMENT_VIEWED = "ktp_document_viewed", "KTP document viewed"
    KTP_DOCUMENT_PURGED = "ktp_document_purged", "KTP document purged"
    VERIFICATION_REVIEW_CLAIMED = (
        "verification_review_claimed",
        "Verification review claimed",
    )
    # session
    SESSION_REFRESH_REPLAY = "session.refresh_replay", "Session refresh replay"


class AuditObjectType(models.TextChoices):
    """The closed `object_type` vocabulary for audited domain entities.

    The Admin audit log endpoint filters on this column and rejects an unknown
    value with `400 VALIDATION_ERROR`, so a value outside this list produces a
    row the Admin audit view can never return — the same unreachable-row
    problem the `action` vocabulary exists to prevent, one column to the right.
    """

    QUEST = "quest", "Quest"
    USER = "user", "User"
    USER_VERIFICATION = "user_verification", "User verification"
    REPORT = "report", "Report"
    PAYMENT_TRANSACTION = "payment_transaction", "Payment transaction"
    WITHDRAWAL = "withdrawal", "Withdrawal"
    LEDGER_TRANSACTION = "ledger_transaction", "Ledger transaction"
    MESSAGE = "message", "Message"


class AuditLog(models.Model):
    """One recorded action by an actor on an object."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        # PROTECT, not SET_NULL: the append-only trigger refuses the UPDATE that
        # SET_NULL would issue, so the declared behaviour could never run and a
        # user deletion would fail with a database error naming a table the
        # caller never touched. PROTECT states the same impossibility as a
        # `ProtectedError` before anything else is collected.
        on_delete=models.PROTECT,
        related_name="audit_entries",
    )
    action = models.CharField(max_length=64, choices=AuditAction.choices)
    # Nullable rather than blank: an action either names the object it touched or
    # names none, and the empty string would be a third state that the catalogue
    # cannot describe.
    object_type = models.CharField(
        max_length=64, null=True, blank=True, choices=AuditObjectType.choices
    )
    object_id = models.UUIDField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Ordering, query indexes, and vocabulary constraints for audit entries."""

        ordering = ["-created_at"]
        # The Admin audit log endpoint filters on `actor_id`, `action`,
        # `object_type`, and `object_id`, each combined with a
        # `created_from`/`created_to` range and ordered by `created_at`. Three
        # indexes cover the three common access patterns: one actor's history,
        # one action across actors, and one object's history. A filter on
        # `object_id` alone cannot use the third index, but queries always pair
        # it with `object_type` in practice — an id without a type is refused
        # by the constraint below.
        indexes = [
            models.Index(fields=["actor", "-created_at"], name="audit_actor_created_idx"),
            models.Index(fields=["action", "-created_at"], name="audit_action_created_idx"),
            models.Index(
                fields=["object_type", "object_id", "-created_at"],
                name="audit_object_created_idx",
            ),
        ]
        constraints = [
            # `choices` guards the API boundary; these guard every other write
            # path, the same way the other closed vocabularies in this project
            # are guarded. A typo here would produce an unfilterable row.
            models.CheckConstraint(
                condition=models.Q(action__in=AuditAction.values),
                name="audit_action_is_from_the_catalogue",
            ),
            models.CheckConstraint(
                condition=models.Q(object_type__isnull=True)
                | models.Q(object_type__in=AuditObjectType.values),
                name="audit_object_type_is_from_the_catalogue",
            ),
            # The two object columns state one fact: which object the action
            # touched. A row with a type and no id, or an id and no type, is
            # half-named and cannot be found by an object history query.
            models.CheckConstraint(
                condition=(
                    models.Q(object_type__isnull=True, object_id__isnull=True)
                    | models.Q(object_type__isnull=False, object_id__isnull=False)
                ),
                name="audit_object_is_named_in_full_or_not_at_all",
            ),
        ]

    def __str__(self) -> str:
        """Format the audit entry with its action code and UTC creation time."""
        return f"{self.action} at {self.created_at:%Y-%m-%dT%H:%M:%SZ}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Insert a new audit entry and refuse any attempt to update an existing row."""
        if not self._state.adding:
            raise ValueError("AUDIT_LOG rows are append-only.")
        super().save(*args, **kwargs)
