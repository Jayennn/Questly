from django.db import models


class QuestStatus(models.TextChoices):
    """Lifecycle state of a quest.

    The full vocabulary is declared now even though only the first transitions
    are implemented, because these strings are the API contract: a client
    branches on them, so renaming one later is a breaking change and adding one
    later is not. `draft` is deliberately absent — it is the client-side form
    phase, never persisted, and never returned.
    """

    OPEN = "open"
    APPLIED = "applied"
    ACCEPTED = "accepted"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    PAID = "paid"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class QuestCategory(models.TextChoices):
    """Permitted quest categories.

    Closed set: prohibited activity is not a category, it is a moderation
    decision on the text.
    """

    DELIVER_OR_COLLECT = "deliver_or_collect"
    BUY_ON_BEHALF = "buy_on_behalf"
    LIGHT_PHYSICAL_ASSISTANCE = "light_physical_assistance"
    QUEUE_OR_WAIT = "queue_or_wait"
    TUTORING = "tutoring"
    CLEANING = "cleaning"
    LIGHT_TECHNICAL_ASSISTANCE = "light_technical_assistance"
