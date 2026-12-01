"""Completion evidence: the photos that back "the work is done" (E-34).

Separate from `quest` because it has its own lifetime: a quest is published once
and moves through states, while evidence is added and removed against it. It also
keeps the storage-facing half of the domain out of the module the Guild listing
imports.

The `(quest, uploaded_by)` pair is not constrained to the assigned Adventurer at
the database level — that would need a join this table cannot express — so the
service enforces it, which is where the quest's state is read under a lock anyway.
"""

import uuid
from typing import Any, cast

from django.db import models

from apps.quests.models.quest import Quest
from apps.users.models import User


class EvidenceModeration(models.TextChoices):
    """What the moderator said about one photo.

    `flagged` is not a refusal: the photo is stored and the participants see it,
    because a person judging the work is better at this than a size check. An
    Admin removes what should not be served at all, and `removed` is the only
    state in which the image stops being reachable.
    """

    APPROVED = "approved"
    FLAGGED = "flagged"
    REMOVED = "removed"


class QuestEvidence(models.Model):
    """One photo attached to a quest's completion.

    The bytes live in object storage under a server-generated key; this row is the
    record that explains them. `object_key` is kept after removal — the object is
    deleted, but the row still says what was removed and by whom, which is what an
    audit trail needs.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quest = models.ForeignKey(
        Quest,
        on_delete=models.CASCADE,
        related_name="evidence",
    )
    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="quest_evidence",
    )

    object_key = models.CharField(max_length=255, unique=True)
    content_type = models.CharField(max_length=64)
    byte_size = models.PositiveIntegerField()
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()

    moderation_status = models.CharField(
        max_length=16,
        choices=EvidenceModeration.choices,
        default=EvidenceModeration.APPROVED,
    )
    moderation_reason = models.CharField(max_length=300, blank=True)

    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="quest_evidence_removed",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("created_at", "id")
        indexes = [
            models.Index(fields=["quest", "created_at"]),
            models.Index(fields=["moderation_status"]),
        ]
        verbose_name_plural = "quest evidence"

    def __str__(self) -> str:
        # `cast`: Django provides `<fk>_id` on every instance, and django-stubs
        # does not declare it.
        quest_id = cast(Any, self).quest_id
        return f"QuestEvidence({quest_id} {self.moderation_status})"
