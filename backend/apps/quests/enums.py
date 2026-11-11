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


class ApplicationStatus(models.TextChoices):
    """Lifecycle state of one Adventurer's application to one quest.

    The full vocabulary is declared now for the same reason as `QuestStatus`:
    clients branch on these strings. Only `applied`, `accepted` and `rejected`
    are reachable in this build; `withdrawn`, `timed_out`, `expired`,
    `cancelled_by_giver` and `cancelled_by_admin` arrive with cancellation and
    the scheduled workers.
    """

    APPLIED = "applied"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    TIMED_OUT = "timed_out"
    EXPIRED = "expired"
    CANCELLED_BY_GIVER = "cancelled_by_giver"
    CANCELLED_BY_ADMIN = "cancelled_by_admin"


# Statuses that count as a live application: a partial unique index keeps one
# per (quest, adventurer), and only these two occupy that slot.
LIVE_APPLICATION_STATUSES = (
    ApplicationStatus.APPLIED,
    ApplicationStatus.ACCEPTED,
)
