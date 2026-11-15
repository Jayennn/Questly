import uuid

from django.db import models
from django.db.models import Q

from apps.quests.enums import LIVE_APPLICATION_STATUSES, ApplicationStatus
from apps.quests.models.quest import Quest
from apps.users.models import User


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
    # Why the Adventurer walked away, when they said. Stored on the assignment
    # rather than on the quest: `Quest.cancellation_reason` is the Quest Giver's
    # reason for calling the whole quest off, and the two are different events.
    # Not `message`: overwriting what the applicant wrote when they applied would
    # destroy the record of what the Quest Giver was shown before accepting.
    cancellation_reason = models.CharField(max_length=300, blank=True)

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
