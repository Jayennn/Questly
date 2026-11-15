import uuid

from django.db import models


class ReportTargetType(models.TextChoices):
    """What a report is about.

    `message` is declared but not reachable: chat does not exist in this build, so
    a report naming a message answers `404` rather than being stored against an
    object nothing can display. The value is kept because a client written to the
    contract sends it, and rejecting it with a sentence is better than a 400 that
    says the enum is wrong.
    """

    QUEST = "quest"
    USER = "user"
    MESSAGE = "message"


class ReportCategory(models.TextChoices):
    """Why something was reported. The six locked values (contract §3.12)."""

    FRAUD = "fraud"
    HARASSMENT = "harassment"
    PROHIBITED_CONTENT = "prohibited_content"
    SPAM = "spam"
    FALSE_INFORMATION = "false_information"
    OTHER = "other"


class ReportStatus(models.TextChoices):
    """Where a report sits.

    `open` is filed and untouched; `forwarded` has been sent to a moderation flow
    and is waiting on that flow's decision. Both are non-terminal, which is why
    they are the default filter on every queue read. `resolved` and `rejected`
    are terminal and record which decision closed them.
    """

    OPEN = "open"
    FORWARDED = "forwarded"
    RESOLVED = "resolved"
    REJECTED = "rejected"


class ReportResolution(models.TextChoices):
    """What closed a report.

    `no_violation` is the "rejected" verdict: the report was judged and found
    unfounded. The other four name the action that followed from it, so a report
    and the decision it produced can be read together.
    """

    QUEST_DELETED = "quest_deleted"
    MESSAGE_DELETED = "message_deleted"
    USER_SUSPENDED = "user_suspended"
    USER_BANNED = "user_banned"
    NO_VIOLATION = "no_violation"


class ModerationActionType(models.TextChoices):
    """One decision an Admin made.

    A separate row from the audit log because it answers a different question: the
    audit log records what happened, this records what was decided about a report
    or an account, and it is what E-43 and E-58 list beside the thing it is about.

    The values with no writer in this build — `quest_delete_refused`,
    `message_deleted`, `report_resolved` — are omitted for the same reason the
    audit catalogue omits them: a row type nothing writes is a filter that returns
    an empty page, which reads as "this never happened".
    """

    QUEST_DELETED = "quest_deleted"
    USER_SUSPENDED = "user_suspended"
    USER_BANNED = "user_banned"
    SANCTION_LIFTED = "sanction_lifted"
    REPORT_FORWARDED = "report_forwarded"
    REPORT_REJECTED = "report_rejected"
    VERIFICATION_APPROVED = "verification_approved"
    VERIFICATION_REJECTED = "verification_rejected"


class Report(models.Model):
    """One person's complaint about one thing.

    A polymorphic target (`target_type` + `target_id`) rather than three nullable
    foreign keys: the ERD models it this way, and a report has to survive its
    target being soft-deleted, which a `PROTECT` foreign key would prevent and a
    `CASCADE` would silently erase.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reporter = models.ForeignKey(
        "users.User",
        on_delete=models.PROTECT,
        related_name="reports_submitted",
    )
    target_type = models.CharField(max_length=16, choices=ReportTargetType.choices)
    target_id = models.UUIDField()
    category = models.CharField(max_length=32, choices=ReportCategory.choices)
    reason = models.TextField()

    status = models.CharField(
        max_length=16,
        choices=ReportStatus.choices,
        default=ReportStatus.OPEN,
    )
    forwarded_to = models.CharField(max_length=32, blank=True)
    forwarded_at = models.DateTimeField(null=True, blank=True)

    resolution = models.CharField(
        max_length=32,
        choices=ReportResolution.choices,
        blank=True,
    )
    resolved_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reports_resolved",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "id")
        constraints = [
            # One live report per reporter per target. A second tap on Report must
            # not create a second row, while a *resolved* report must not block
            # reporting the same thing again if it recurs.
            models.UniqueConstraint(
                fields=["reporter", "target_type", "target_id"],
                condition=models.Q(
                    status__in=(ReportStatus.OPEN, ReportStatus.FORWARDED)
                ),
                name="one_live_report_per_reporter_and_target",
            ),
        ]
        indexes = [
            models.Index(fields=["target_type", "target_id"]),
            models.Index(fields=["status", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.target_type}:{self.target_id} ({self.status})"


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
