"""Two-way ratings on a paid quest.

One row per reviewer per quest, and the reviewee is resolved from the caller's
role rather than accepted from the request: a client that could name a reviewee
could rate a stranger. Ratings are immutable once submitted, which is why the
table has no update path and the constraint is on `(quest, reviewer)`.
"""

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
            # Ratings are immutable (user story 51), so a second submission is a
            # conflict rather than an edit.
            models.UniqueConstraint(
                fields=["quest", "reviewer"],
                name="one_rating_per_reviewer_per_quest",
            ),
            # The range is a rule, not a convention the next writer can break:
            # a 0 or a 6 would silently skew every average computed from this
            # table.
            models.CheckConstraint(
                condition=models.Q(score__gte=MIN_SCORE)
                & models.Q(score__lte=MAX_SCORE),
                name="rating_score_between_1_and_5",
            ),
            # A reviewer cannot be their own reviewee, which is the database half
            # of "the client cannot choose a reviewee".
            models.CheckConstraint(
                condition=~models.Q(reviewer=models.F("reviewee")),
                name="rating_reviewer_is_not_reviewee",
            ),
        ]

    def __str__(self) -> str:
        # Raw columns: pyright's django-stubs does not model `<fk>_id`, and
        # reading the related objects here would query inside `__str__`.
        reviewer_id = self.reviewer_id  # type: ignore[attr-defined]
        reviewee_id = self.reviewee_id  # type: ignore[attr-defined]
        return f"{reviewer_id} rated {reviewee_id} {self.score}/5"
