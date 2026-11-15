"""Two-way ratings on a paid quest.

One row per reviewer per quest, and the reviewee is resolved from the caller's
role rather than accepted from the request: a client that could name a reviewee
could rate a stranger. Ratings are immutable once submitted, which is why the
table has no update path and the constraint is on `(quest, reviewer)`.

One module per concept, re-exported here because `apps.ratings.models` is the name
Django, the migrations and every caller already use.

- `rating` — `Rating`, and the score and review bounds its constraints enforce.
"""

from .rating import MAX_REVIEW_LENGTH, MAX_SCORE, MIN_SCORE, Rating

__all__ = [
    "MAX_REVIEW_LENGTH",
    "MAX_SCORE",
    "MIN_SCORE",
    "Rating",
]
