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

    Every value is reachable: `applied` at submission, `accepted` and `rejected`
    at the Quest Giver's decision, `withdrawn` when the Adventurer gives up an
    assignment (E-30), `timed_out` when the start window closes (T13),
    `expired` when the quest deadline passes with the application still live,
    and the two `cancelled_by_*` values when a Quest Giver or an Admin ends it.

    `accepted` is the only state that outlives the work: it is kept through
    `in_progress`, `completed` and `paid`, which is what makes "the accepted
    application" answerable for a finished quest.
    """

    APPLIED = "applied"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    WITHDRAWN_PENDING = "withdrawn_pending"
    WITHDRAWN_BY_GIVER = "withdrawn_by_giver"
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
