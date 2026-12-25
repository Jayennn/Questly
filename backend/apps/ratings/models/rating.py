"""The rating row, and the bounds its constraints enforce."""

import uuid

from django.db import models

from apps.quests.models import Quest
from apps.users.models import User

MIN_SCORE = 1
MAX_SCORE = 5
MAX_REVIEW_LENGTH = 500


class Rating(models.Model):
    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quest = models.ForeignKey(
        Quest,
        on_delete=models.PROTECT,
        related_name="ratings",
    )
    reviewer = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="ratings_given",
    )
    reviewee = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="ratings_received",
    )
    score = models.PositiveSmallIntegerField()
    review = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "id")
        constraints = [
            models.UniqueConstraint(
                fields=["quest", "reviewer"],
                name="one_rating_per_reviewer_per_quest",
            ),
            models.CheckConstraint(
                condition=models.Q(score__gte=MIN_SCORE)
                & models.Q(score__lte=MAX_SCORE),
                name="rating_score_between_1_and_5",
            ),
            models.CheckConstraint(
                condition=~models.Q(reviewer=models.F("reviewee")),
                name="rating_reviewer_is_not_reviewee",
            ),
        ]

    def __str__(self) -> str:
        reviewer_id = self.reviewer_id  # type: ignore[attr-defined]
        reviewee_id = self.reviewee_id  # type: ignore[attr-defined]
        return f"{reviewer_id} rated {reviewee_id} {self.score}/5"
