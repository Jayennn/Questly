import uuid

from django.db import models
from django.db.models import F, Q

from apps.quests.enums import QuestCategory, QuestStatus
from apps.users.models import User

# Bounds that the database enforces. They mirror the API contract's rules for
# POST /api/v1/quests, and they live here as well because a rule that exists only
# in a serializer is not a rule — it is a convention the next writer can break.
MIN_PAYMENT_AMOUNT = 10_000
MAX_PAYMENT_AMOUNT = 5_000_000
MIN_LEVEL = 1
MAX_LEVEL = 50


class LiveQuestManager(models.Manager):
    """The default manager: quests that have not been deleted.

    Filtering here rather than in each read is the point. A soft delete is only
    real if every path honours it, and a rule repeated in eight querysets is a
    rule the ninth forgets. The moderation endpoints opt out explicitly with
    `all_objects`, which is the only place a deleted quest needs to be found.
    """

    def get_queryset(self) -> models.QuerySet:
        return super().get_queryset().filter(deleted_at__isnull=True)


class Quest(models.Model):
    """A paid, hyperlocal task.

    Money is whole rupiah as an integer: the product has no sub-unit, and a
    float would make an escrow balance depend on rounding. Location is stored as
    plain decimal degrees for now; the fuzzy area and the spatial index arrive
    with the Guild browse endpoint, which is where they are actually needed.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    quest_giver = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="quests",
    )

    title = models.CharField(max_length=100)
    description = models.TextField()
    category = models.CharField(max_length=32, choices=QuestCategory.choices)
    payment_amount = models.PositiveIntegerField(
        help_text="Whole rupiah, held in escrow once publishing exists.",
    )
    minimum_level = models.PositiveSmallIntegerField(default=MIN_LEVEL)

    status = models.CharField(
        max_length=16,
        choices=QuestStatus.choices,
        default=QuestStatus.OPEN,
    )

    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)

    start_by = models.DateTimeField()
    expires_at = models.DateTimeField()

    # Lifecycle timestamps. Each is written by the transition that reaches the
    # status it names, so the history of a quest is readable without replaying
    # the audit log. All nullable: a quest that never got that far has no time.
    accepted_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    # Written once, at completion: `completed_at + AUTO_RELEASE_HOURS` under the
    # policy in force then. Stored rather than derived so that changing the
    # configured window cannot move the deadline of a quest already waiting on
    # its Quest Giver — the promise was made when the work was finished.
    #
    # Null means no promise: the quest is not completed, or it was completed
    # while the sweep was disabled. Such a quest waits for a manual confirmation.
    confirmation_deadline_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.CharField(max_length=300, blank=True)
    # Number of times the Quest Giver used the 15-minute accidental-accept
    # reassign grace window (capped at 1 per quest).
    reassign_count = models.PositiveSmallIntegerField(default=0)
    # Number of times the Quest Giver requested evidence revision (capped at 2).
    revision_count = models.PositiveSmallIntegerField(default=0)
    revision_note = models.CharField(max_length=300, blank=True)

    # Soft delete. The row is retained so financial and audit history stays
    # intact and `LEDGER_ENTRY.reference_id` does not dangle; a hard delete would
    # break both. `deleted_at` is what every read filters on, so a deleted quest
    # disappears from the Guild and from non-participant reads without losing the
    # record of what happened.
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="quests_deleted",
    )
    deletion_reason = models.CharField(max_length=500, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Two managers, and the default is named rather than implied by declaration
    # order: Django uses the default for related-object lookups and `in_bulk`, and
    # a default that included deleted rows would put them back into every read.
    all_objects = models.Manager()
    objects = LiveQuestManager()

    class Meta:
        default_manager_name = "objects"
        ordering = ("-created_at", "id")
        constraints = [
            models.CheckConstraint(
                condition=Q(expires_at__gt=F("start_by")),
                name="quest_expires_after_start_by",
            ),
            models.CheckConstraint(
                condition=Q(payment_amount__gte=MIN_PAYMENT_AMOUNT)
                & Q(payment_amount__lte=MAX_PAYMENT_AMOUNT),
                name="quest_payment_amount_bounds",
            ),
            models.CheckConstraint(
                condition=Q(minimum_level__gte=MIN_LEVEL)
                & Q(minimum_level__lte=MAX_LEVEL),
                name="quest_minimum_level_bounds",
            ),
            models.CheckConstraint(
                condition=Q(latitude__gte=-90) & Q(latitude__lte=90),
                name="quest_latitude_bounds",
            ),
            models.CheckConstraint(
                condition=Q(longitude__gte=-180) & Q(longitude__lte=180),
                name="quest_longitude_bounds",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.status})"
