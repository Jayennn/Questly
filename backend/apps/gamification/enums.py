from django.db import models


class XpReason(models.TextChoices):
    """Why XP was awarded.

    One value today because XP has exactly one source: a quest reaching `paid`
    (FR-029). A rating deliberately awards nothing — the contract is explicit
    that XP is granted at payment, not at review — so adding a value here is a
    product decision rather than a convenience.
    """

    QUEST_PAID = "quest_paid"
