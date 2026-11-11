import uuid

from django.db import models
from django.db.models import F, Q

from apps.quests.enums import (
    LIVE_APPLICATION_STATUSES,
    ApplicationStatus,
    QuestCategory,
    QuestStatus,
)
from apps.users.models import User

# Bounds that the database enforces. They mirror the API contract's rules for
# POST /api/quests, and they live here as well because a rule that exists only
# in a serializer is not a rule — it is a convention the next writer can break.
MIN_PAYMENT_AMOUNT = 10_000
MAX_PAYMENT_AMOUNT = 5_000_000
MIN_LEVEL = 1
MAX_LEVEL = 50


class Quest(models.Model):
    """A paid, hyperlocal task.

    Money is whole rupiah as an integer: the product has no sub-unit, and a
    float would make an escrow balance depend on rounding. Location is stored as
    plain decimal degrees for now; the fuzzy area and the spatial index arrive
    with the Guild browse endpoint, which is where they are actually needed.
    """

    objects = models.Manager()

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
    paid_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.CharField(max_length=300, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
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


class QuestApplication(models.Model):
    """One Adventurer's application to one quest.

    Two invariants are enforced by partial unique indexes rather than by view
    code, because both are races that a check-then-insert cannot win:

    - one live application per (quest, adventurer): a second tap on Apply must
      not create a second row, while a *rejected* application must not block
      reapplying if the quest returns to open;
    - one accepted application per quest: the one-Adventurer rule.
    """

    objects = models.Manager()

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    quest = models.ForeignKey(
        Quest,
        on_delete=models.CASCADE,
        related_name="applications",
    )
    adventurer = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="quest_applications",
    )

    status = models.CharField(
        max_length=20,
        choices=ApplicationStatus.choices,
        default=ApplicationStatus.APPLIED,
    )
    message = models.CharField(max_length=300, blank=True)

    applied_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-applied_at", "id")
        constraints = [
            models.UniqueConstraint(
                fields=["quest", "adventurer"],
                condition=Q(status__in=LIVE_APPLICATION_STATUSES),
                name="one_live_application_per_adventurer",
            ),
            models.UniqueConstraint(
                fields=["quest"],
                condition=Q(status=ApplicationStatus.ACCEPTED),
                name="one_accepted_application_per_quest",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.adventurer} -> {self.quest} ({self.status})"
