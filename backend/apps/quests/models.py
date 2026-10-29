"""Quests, the place each one happens, and the applications against them.

Three tables carry the marketplace: the quest itself, one location row holding
both the precise coordinate and the fuzzy area that is safe to show, and the
applications Adventurers make against a quest. The accepted application *is* the
assignment: there is no separate assignment row, so "at most one accepted
application per quest" and "at most one Adventurer working a quest" are the same
database fact.

Timestamps record when the state machine moved, and the schema refuses the
combinations that would make a movement unauditable: a paid quest without a
payment time, a completed quest without the auto-release deadline derived from
it, a deletion without a reason. The timestamps of *past* assignments are
deliberately unconstrained, because a quest that was accepted and then reopened
keeps the evidence of the assignment that ended.

Money is not in this module. A quest's funds live in the escrow hold and the
ledger; `payment_amount` here is the value that was committed, and the hold row
points at this table so that one quest cannot hold escrow twice.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.gis.db import models
from django.db import connection
from django.db.models.expressions import RawSQL
from django.utils import timezone

#: Whole rupiah. The lower bound keeps a quest worth the escrow round trip, and
#: the upper bound keeps a mistake from locking a student's whole balance.
MIN_QUEST_PAYMENT = 10_000
MAX_QUEST_PAYMENT = 5_000_000

#: Content bounds. The maximum title length is configuration because it is a
#: locked product value; the rest are contract constants.
MIN_TITLE_LENGTH = 5
MIN_DESCRIPTION_LENGTH = 20
MAX_DESCRIPTION_LENGTH = 2000
MAX_LOCATION_LABEL_LENGTH = 120

#: Levels run from the first to the fiftieth; a requirement outside that range
#: could never be met by any account.
MIN_MINIMUM_LEVEL = 1
MAX_MINIMUM_LEVEL = 50

#: How far ahead a quest deadline may sit. A deadline under an hour expires
#: before anyone can reach it; one beyond two weeks holds escrow indefinitely.
MIN_EXPIRY_WINDOW = timedelta(hours=1)
MAX_EXPIRY_WINDOW = timedelta(days=14)

#: The uncertainty radius of the fuzzy area, in metres. The centre is derived
#: once per quest and never recomputed per read, so an observer cannot average
#: several readings back to the precise coordinate.
FUZZY_RADIUS_M = 500

#: A device-reported accuracy beyond this is noise, not a measurement.
MAX_LOCATION_ACCURACY_M = 5000

#: PostgreSQL sequence behind `LocationUpdate.seq`. A sequence rather than
#: `MAX(seq) + 1`, which would need a table-wide lock and would let two
#: concurrent updates read the same maximum and collide.
LOCATION_SEQUENCE = "quest_location_update_seq"


class QuestStatus(models.TextChoices):
    """The persisted quest states.

    The drafting phase is a client-side form and is never stored: publication
    creates a row already `open`. A deleted quest is not a status either, because
    deletion is a soft-delete flag on the row.
    """

    OPEN = "open", "Open"
    APPLIED = "applied", "Applied"
    ACCEPTED = "accepted", "Accepted"
    IN_PROGRESS = "in_progress", "In progress"
    COMPLETED = "completed", "Completed"
    PAID = "paid", "Paid"
    CANCELLED = "cancelled", "Cancelled"
    EXPIRED = "expired", "Expired"


#: Statuses after which nothing else happens to the quest.
TERMINAL_STATUSES: frozenset[str] = frozenset(
    {QuestStatus.PAID, QuestStatus.CANCELLED, QuestStatus.EXPIRED}
)

#: Statuses in which one Adventurer holds the assignment.
ASSIGNED_STATUSES: frozenset[str] = frozenset(
    {QuestStatus.ACCEPTED, QuestStatus.IN_PROGRESS, QuestStatus.COMPLETED, QuestStatus.PAID}
)


class QuestCategory(models.TextChoices):
    """The seven kinds of errand the MVP permits.

    The vocabulary is closed. Prohibited activity is not a category value: it is
    detected by moderation on the title and description.
    """

    DELIVER_OR_COLLECT = "deliver_or_collect", "Deliver or collect"
    BUY_ON_BEHALF = "buy_on_behalf", "Buy on behalf"
    LIGHT_PHYSICAL_ASSISTANCE = "light_physical_assistance", "Light physical assistance"
    QUEUE_OR_WAIT = "queue_or_wait", "Queue or wait"
    TUTORING = "tutoring", "Tutoring"
    CLEANING = "cleaning", "Cleaning"
    LIGHT_TECHNICAL_ASSISTANCE = "light_technical_assistance", "Light technical assistance"


class ApplicationStatus(models.TextChoices):
    """What became of one application.

    `withdrawn` and `timed_out` are the two outcomes that count against an
    Adventurer's reputation, because in both the accepted Adventurer left after
    acceptance. `expired`, `cancelled_by_giver`, and `cancelled_by_admin` are
    neutral: the applicant did not choose to leave.
    """

    APPLIED = "applied", "Applied"
    ACCEPTED = "accepted", "Accepted"
    REJECTED = "rejected", "Rejected"
    WITHDRAWN = "withdrawn", "Withdrawn"
    TIMED_OUT = "timed_out", "Timed out"
    EXPIRED = "expired", "Expired"
    CANCELLED_BY_GIVER = "cancelled_by_giver", "Cancelled by the Quest Giver"
    CANCELLED_BY_ADMIN = "cancelled_by_admin", "Cancelled by an Admin"


#: An application that still waits for a decision. Every other status is final.
LIVE_APPLICATION_STATUSES: frozenset[str] = frozenset({ApplicationStatus.APPLIED})


class Quest(models.Model):
    """One published errand, its payment, and where it is in its lifecycle.

    No code writes `status` directly: every change is a named transition in the
    state machine service, and the transition owns its escrow effect. The
    constraints here are the backstop for the paths that do not go through it —
    a queryset update, a data repair, a worker — so a quest cannot exist in a
    state the lifecycle never produces.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quest_giver = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="published_quests",
    )
    title = models.CharField(max_length=settings.MAX_QUEST_TITLE_LENGTH)
    description = models.TextField()
    category = models.CharField(max_length=32, choices=QuestCategory.choices)
    payment_amount = models.BigIntegerField()
    minimum_level = models.IntegerField()
    status = models.CharField(max_length=16, choices=QuestStatus.choices, default=QuestStatus.OPEN)

    # The two deadlines the Quest Giver chooses: when work may begin, and when
    # the quest stops being worth doing. `start_by` is per quest rather than a
    # global timeout, because a two-hour grace period is added to it by the
    # assignment-timeout worker.
    start_by = models.DateTimeField()
    expires_at = models.DateTimeField()

    # Movement timestamps. `accepted_at` and `started_at` survive a reopening,
    # because they are the history of an assignment that ended rather than a
    # claim about the current status.
    accepted_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    # Completion plus the configured auto-release window: the moment the funds
    # are released without the Quest Giver acting.
    confirmation_deadline_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    # Soft deletion. A deleted quest keeps its row so its ledger history stays
    # readable; the three fields are written together or not at all.
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="deleted_quests",
    )
    deletion_reason = models.CharField(max_length=500, null=True, blank=True)

    # `default` rather than `auto_now_add`, so a data repair can record when a
    # quest was actually published and the expiry window can be checked against
    # that moment.
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        """Ordering, indexes, and the integrity rules a quest carries."""

        ordering = ["-created_at"]
        indexes = [
            # The Guild reads open quests by deadline; the owner reads theirs by
            # creation. One index each, rather than a scan per request.
            models.Index(fields=["status", "expires_at"], name="quest_status_expires_idx"),
            models.Index(fields=["quest_giver", "-created_at"], name="quest_giver_created_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    payment_amount__gte=MIN_QUEST_PAYMENT,
                    payment_amount__lte=MAX_QUEST_PAYMENT,
                ),
                name="quest_payment_within_bounds",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    minimum_level__gte=MIN_MINIMUM_LEVEL,
                    minimum_level__lte=MAX_MINIMUM_LEVEL,
                ),
                name="quest_minimum_level_within_bounds",
            ),
            # Both vocabularies are closed. A status or category outside them
            # would be invisible to every filter and every state-machine guard.
            models.CheckConstraint(
                condition=models.Q(status__in=QuestStatus.values),
                name="quest_status_is_known",
            ),
            models.CheckConstraint(
                condition=models.Q(category__in=QuestCategory.values),
                name="quest_category_is_known",
            ),
            # The description bounds are expressed in SQL because Django has no
            # lookup for a string's length, and the rule must hold for every
            # write path rather than only for the ones that validate a body.
            models.CheckConstraint(
                condition=RawSQL(
                    "length(description) BETWEEN %s AND %s",
                    (MIN_DESCRIPTION_LENGTH, MAX_DESCRIPTION_LENGTH),
                    output_field=models.BooleanField(),
                ),
                name="quest_description_within_bounds",
            ),
            models.CheckConstraint(
                condition=models.Q(start_by__lt=models.F("expires_at")),
                name="quest_start_precedes_expiry",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    expires_at__gte=models.F("created_at") + MIN_EXPIRY_WINDOW,
                    expires_at__lte=models.F("created_at") + MAX_EXPIRY_WINDOW,
                ),
                name="quest_expiry_window_within_bounds",
            ),
            # A terminal money movement is only auditable with its timestamp, and
            # a timestamp for a movement that did not happen is a false record.
            # Both directions are one invariant each.
            models.CheckConstraint(
                condition=(
                    models.Q(status=QuestStatus.PAID, paid_at__isnull=False)
                    | (~models.Q(status=QuestStatus.PAID) & models.Q(paid_at__isnull=True))
                ),
                name="quest_paid_has_a_timestamp",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status=QuestStatus.CANCELLED, cancelled_at__isnull=False)
                    | (
                        ~models.Q(status=QuestStatus.CANCELLED)
                        & models.Q(cancelled_at__isnull=True)
                    )
                ),
                name="quest_cancelled_has_a_timestamp",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        status__in=[QuestStatus.COMPLETED, QuestStatus.PAID],
                        completed_at__isnull=False,
                    )
                    | (
                        ~models.Q(status__in=[QuestStatus.COMPLETED, QuestStatus.PAID])
                        & models.Q(completed_at__isnull=True)
                    )
                ),
                name="quest_completed_has_a_timestamp",
            ),
            # The auto-release deadline is derived from completion, so the two
            # exist together; a completion without one would hold escrow forever.
            models.CheckConstraint(
                condition=(
                    models.Q(completed_at__isnull=False, confirmation_deadline_at__isnull=False)
                    | models.Q(completed_at__isnull=True, confirmation_deadline_at__isnull=True)
                ),
                name="quest_confirmation_deadline_matches_completion",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        deleted_at__isnull=False,
                        deleted_by__isnull=False,
                        deletion_reason__isnull=False,
                    )
                    | models.Q(
                        deleted_at__isnull=True,
                        deleted_by__isnull=True,
                        deletion_reason__isnull=True,
                    )
                ),
                name="quest_deletion_fields_are_set_together",
            ),
        ]

    @property
    def is_deleted(self) -> bool:
        """Whether this quest has been soft-deleted."""
        return self.deleted_at is not None

    @property
    def is_terminal(self) -> bool:
        """Whether the quest has reached a state nothing else follows."""
        return self.status in TERMINAL_STATUSES

    @property
    def has_assignment(self) -> bool:
        """Whether an Adventurer currently holds this quest."""
        return self.status in ASSIGNED_STATUSES

    def __str__(self) -> str:
        """Format the quest with its title, status, and payment."""
        return f"{self.title} ({self.status}, {self.payment_amount})"


class QuestLocation(models.Model):
    """Where one quest happens, in both the precise and the public form.

    One row per quest, holding the exact coordinate and the fuzzy area derived
    once from it. The two are written together at publication and purged
    together when the quest resolves, so a viewer either sees an area or sees
    nothing: there is no state in which the precise coordinate survives without
    its cover.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quest = models.OneToOneField("quests.Quest", on_delete=models.CASCADE, related_name="location")
    precise_point = models.PointField(geography=True, null=True, blank=True)
    fuzzy_area = models.PolygonField(geography=True, null=True, blank=True)
    #: A human-readable area name shown next to the fuzzy location. Never an
    #: address, because the point it describes is only approximate.
    label = models.CharField(max_length=MAX_LOCATION_LABEL_LENGTH, blank=True, default="")
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        """The one integrity rule a location row carries."""

        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(precise_point__isnull=False, fuzzy_area__isnull=False)
                    | models.Q(precise_point__isnull=True, fuzzy_area__isnull=True)
                ),
                name="quest_location_coordinates_are_purged_together",
            ),
        ]

    @property
    def is_purged(self) -> bool:
        """Whether the coordinates have been deleted."""
        return self.precise_point is None and self.fuzzy_area is None

    def purge(self) -> None:
        """Delete both coordinate representations, permanently.

        A resolved quest has no reason to keep a participant's location, and
        hiding the values behind a permission check would leave them readable by
        any future code path that forgets the check. Purging is what makes the
        privacy rule a property of the data rather than of the reader.
        """
        self.precise_point = None
        self.fuzzy_area = None
        self.updated_at = timezone.now()
        self.save(update_fields=["precise_point", "fuzzy_area", "updated_at"])

    def __str__(self) -> str:
        """Format the location row with its quest and whether it still has coordinates."""
        state = "purged" if self.is_purged else "retained"
        return f"location for quest {self.quest_id} ({state})"


class LocationUpdate(models.Model):
    """One position report from the Adventurer currently holding a quest.

    Positional history is ephemeral by design: the rows are deleted when the
    quest resolves and when the assignment passes to someone else, so a new
    Adventurer never inherits a predecessor's movements. `seq` is the polling
    watermark, allocated from a database sequence, which is what lets a client
    ask for "everything after this" without a timestamp tie-break.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quest = models.ForeignKey(
        "quests.Quest", on_delete=models.CASCADE, related_name="location_updates"
    )
    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="location_updates"
    )
    point = models.PointField(geography=True)
    #: Stored for quality assessment only. Never returned to a Quest Giver,
    #: because a reported accuracy reveals how the device was being used.
    accuracy_m = models.IntegerField(null=True, blank=True)
    seq = models.BigIntegerField()
    recorded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        """Ordering and the rules that keep the watermark honest."""

        ordering = ["seq"]
        indexes = [
            models.Index(fields=["quest", "-seq"], name="location_update_quest_seq_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["quest", "seq"], name="one_location_update_seq_per_quest"
            ),
            models.CheckConstraint(
                condition=models.Q(accuracy_m__isnull=True)
                | models.Q(accuracy_m__gte=0, accuracy_m__lte=MAX_LOCATION_ACCURACY_M),
                name="location_update_accuracy_is_plausible",
            ),
        ]

    def __str__(self) -> str:
        """Format the update with its quest, watermark, and recorded time."""
        return f"location update {self.seq} for quest {self.quest_id}"


class QuestApplication(models.Model):
    """One Adventurer's application to one quest, and what became of it.

    The accepted row is the assignment: it is what grants access to the precise
    location and the conversation, and what the start, proof, and cancellation
    transitions act on. Several applications may wait at once, so selecting one
    has to be atomic and has to decide the others in the same transaction.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quest = models.ForeignKey("quests.Quest", on_delete=models.CASCADE, related_name="applications")
    # Protected rather than cascaded: reputation aggregates count `withdrawn`
    # and `timed_out` rows, so deleting an account must not silently rewrite its
    # history.
    adventurer = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="applications"
    )
    status = models.CharField(
        max_length=20, choices=ApplicationStatus.choices, default=ApplicationStatus.APPLIED
    )
    applied_at = models.DateTimeField(default=timezone.now)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        """Ordering and the uniqueness rules that make selection safe."""

        ordering = ["applied_at"]
        indexes = [
            models.Index(fields=["quest", "status"], name="application_quest_status_idx"),
            models.Index(fields=["adventurer", "status"], name="application_adventurer_idx"),
        ]
        constraints = [
            # One undecided application per Adventurer per quest. A decided row
            # does not block a later attempt, which is what the partial condition
            # buys over a plain unique pair.
            models.UniqueConstraint(
                fields=["quest", "adventurer"],
                condition=models.Q(status=ApplicationStatus.APPLIED),
                name="one_live_application_per_adventurer_per_quest",
            ),
            # At most one Adventurer holds a quest, so at most one application is
            # accepted. Two would split one escrow hold between them.
            models.UniqueConstraint(
                fields=["quest"],
                condition=models.Q(status=ApplicationStatus.ACCEPTED),
                name="one_accepted_application_per_quest",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=ApplicationStatus.values),
                name="application_status_is_known",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status=ApplicationStatus.APPLIED, decided_at__isnull=True)
                    | (
                        ~models.Q(status=ApplicationStatus.APPLIED)
                        & models.Q(decided_at__isnull=False)
                    )
                ),
                name="application_decision_has_a_timestamp",
            ),
        ]

    @property
    def is_live(self) -> bool:
        """Whether this application still waits for a decision."""
        return self.status in LIVE_APPLICATION_STATUSES

    @property
    def counts_against_trust(self) -> bool:
        """Whether this outcome is the Adventurer's own leaving after acceptance."""
        return self.status in (ApplicationStatus.WITHDRAWN, ApplicationStatus.TIMED_OUT)

    def __str__(self) -> str:
        """Format the application with its applicant, quest, and status."""
        return f"application {self.id} to quest {self.quest_id} ({self.status})"


def allocate_location_seq(count: int = 1) -> list[int]:
    """Reserve `count` watermark values for location updates.

    Values come from a database sequence, so two concurrent reports cannot read
    the same maximum and collide on the unique index. They are returned in
    ascending order and are not per-quest: a watermark only has to be monotonic
    and unique within the quest it is stored against, which the unique index
    enforces.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT nextval(%s) FROM generate_series(1, %s)",
            [LOCATION_SEQUENCE, count],
        )
        return [row[0] for row in cursor.fetchall()]
