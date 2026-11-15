"""One person's complaint about one thing, and the vocabulary it is filed in."""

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
