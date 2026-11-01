"""Quest services: the operations that move a quest through its lifecycle.

Every quest status change in the platform goes through this module, and every one
of them runs inside a single transaction that locks the quest row, applies the
guards of the transition table, and performs the escrow effect the movement
implies. Money and status therefore move together or not at all.

Nothing here posts a ledger entry itself. The escrow module owns the hold,
release, and refund journals, and these operations call it, so the one release
rule — ninety percent to the Adventurer and ten percent to the platform — lives
in exactly one place. Confirmation and scheduled auto-release share one function
for the same reason: a worker must not be able to drift from the confirmation it
is standing in for.

Trust Score is not computed here. The stored event that records a failure to
deliver is the application's own terminal status (`withdrawn`, `timed_out`,
`expired`) together with the quest's status, and a later scoring pass reads those
events. This module makes the events correct and stops there, so a scoring rule
can change without touching the lifecycle.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from typing import cast

from django.conf import settings
from django.contrib.gis.geos import Point, Polygon
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.exceptions import ApiError
from apps.accounts.models import AccountStatus, User, VerificationStatus
from apps.escrow.services import hold, refund, release
from apps.quests.models import (
    FUZZY_BUFFER_DEGREES,
    LOCATION_SEQUENCE,
    ApplicationStatus,
    LocationUpdate,
    Quest,
    QuestApplication,
    QuestLocation,
    QuestStatus,
)
from apps.quests.state_machine import (
    APPLY,
    APPROVE,
    CANCEL,
    CANCEL_ASSIGNMENT,
    COMPLETE,
    CONFIRM,
    DELETE,
    EXPIRE_ASSIGNED,
    EXPIRE_UNASSIGNED,
    REJECT,
    START,
    TIMEOUT_ASSIGNMENT,
    require_transition,
)
from config.sequences import allocate

#: Reasons recorded with a refund's audit entry, so an operator can tell why a
#: quest's money came back without reading the status history.
REFUND_QUEST_CANCELLED = "quest_cancelled"
REFUND_QUEST_EXPIRED = "quest_expired"
REFUND_QUEST_DELETED = "quest_deleted"


# --- publishing ---------------------------------------------------------------


def publish_quest(
    *,
    giver: User,
    title: str,
    description: str,
    category: str,
    payment_amount: int,
    minimum_level: int,
    start_by: datetime,
    expires_at: datetime,
    latitude: float | None = None,
    longitude: float | None = None,
    location_label: str = "",
) -> Quest:
    """Publish a quest and commit its payment to escrow in one transaction.

    The row is created first and the hold second, because a hold points at the
    quest it funds; a refused hold rolls the whole transaction back, so a quest is
    never published without the money that pays for it. When geographic coordinates
    are supplied, the location record is created with both the exact point and the
    derived fuzzy area in the same atomic block.

    Field validation and content moderation belong to the request boundary and to
    the moderation service, not here: this function receives values that already
    passed them, and the schema constraints are the backstop for the rest.
    """
    _require_active(giver)
    _require_verified(giver)
    with transaction.atomic():
        quest = Quest.objects.create(
            quest_giver=giver,
            title=title,
            description=description,
            category=category,
            payment_amount=payment_amount,
            minimum_level=minimum_level,
            status=QuestStatus.OPEN,
            start_by=start_by,
            expires_at=expires_at,
        )
        if latitude is not None and longitude is not None:
            precise_point = Point(longitude, latitude, srid=4326)
            fuzzy_area = cast(Polygon, precise_point.buffer(FUZZY_BUFFER_DEGREES))
            fuzzy_area.srid = 4326
            QuestLocation.objects.create(
                quest=quest,
                precise_point=precise_point,
                fuzzy_area=fuzzy_area,
                label=location_label,
            )
        hold(giver=giver, quest_id=quest.id, amount=payment_amount)
    return quest


# --- applications -------------------------------------------------------------


def apply_to_quest(*, quest_id: uuid.UUID, adventurer: User) -> QuestApplication:
    """Record an application and put the quest under review.

    A second application while the quest is already under review is legal and
    leaves the status unchanged, which is what makes choosing one of several
    applicants reachable at all. The guards run in the fixed order the contract
    documents, so a request failing several conditions always gets the same code.
    """
    _require_active(adventurer)
    _require_verified(adventurer)
    moment = timezone.now()
    with transaction.atomic():
        quest = _lock_quest(quest_id)
        if quest.quest_giver_id == adventurer.pk:
            raise ApiError(
                "SELF_APPLICATION_FORBIDDEN",
                "A Quest Giver cannot apply to their own quest.",
            )
        require_transition(quest, APPLY)
        if quest.expires_at <= moment:
            raise ApiError("QUEST_EXPIRED", "The quest deadline has passed.")
        if adventurer.level < quest.minimum_level:
            raise ApiError(
                "LEVEL_REQUIREMENT_NOT_MET",
                "The quest requires a higher level than this account has reached.",
            )
        already_live = quest.applications.filter(
            adventurer=adventurer,
            status__in=(ApplicationStatus.APPLIED, ApplicationStatus.ACCEPTED),
        ).exists()
        if already_live:
            raise ApiError(
                "APPLICATION_ALREADY_EXISTS",
                "This account already has a live application for the quest.",
            )
        application = QuestApplication.objects.create(quest=quest, adventurer=adventurer)
        quest.status = QuestStatus.APPLIED
        quest.save(update_fields=["status"])
    return application


def approve_application(
    *, quest_id: uuid.UUID, giver: User, application_id: uuid.UUID
) -> QuestApplication:
    """Accept one application and reject every other one that is still waiting.

    The accepted row *is* the assignment. Rejecting the rest happens in the same
    transaction, so a quest can never be left accepted while a second applicant
    still holds an undecided claim on the same work. An applicant who was
    sanctioned after applying is refused rather than silently accepted, because
    approval hands over work and a precise location.
    """
    moment = timezone.now()
    with transaction.atomic():
        quest = _lock_quest(quest_id)
        _require_giver(quest, giver)
        require_transition(quest, APPROVE)
        application = _lock_application(quest, application_id)
        if application.status != ApplicationStatus.APPLIED:
            raise ApiError(
                "APPLICATION_NOT_DECIDABLE",
                "This application is not awaiting a decision.",
            )
        _require_eligible(application.adventurer)
        application.status = ApplicationStatus.ACCEPTED
        application.decided_at = moment
        application.save(update_fields=["status", "decided_at"])
        quest.applications.filter(status=ApplicationStatus.APPLIED).update(
            status=ApplicationStatus.REJECTED, decided_at=moment
        )
        quest.status = QuestStatus.ACCEPTED
        quest.accepted_at = moment
        quest.save(update_fields=["status", "accepted_at"])
    return application


def reject_application(*, quest_id: uuid.UUID, giver: User, application_id: uuid.UUID) -> Quest:
    """Reject one applicant and keep or return the quest to the Guild.

    The quest stays under review while another application is still undecided and
    returns to `open` only when none remains, so a Quest Giver who has rejected
    one candidate does not silently close the quest to everyone else. The escrow
    stays held either way, because the quest is still worth doing.
    """
    moment = timezone.now()
    with transaction.atomic():
        quest = _lock_quest(quest_id)
        _require_giver(quest, giver)
        require_transition(quest, REJECT)
        application = _lock_application(quest, application_id)
        if application.status != ApplicationStatus.APPLIED:
            raise ApiError(
                "APPLICATION_NOT_DECIDABLE",
                "This application is not awaiting a decision.",
            )
        application.status = ApplicationStatus.REJECTED
        application.decided_at = moment
        application.save(update_fields=["status", "decided_at"])
        still_waiting = quest.applications.filter(status=ApplicationStatus.APPLIED).exists()
        if not still_waiting:
            quest.status = QuestStatus.OPEN
            quest.save(update_fields=["status"])
    return quest


# --- work ---------------------------------------------------------------------


def start_work(*, quest_id: uuid.UUID, adventurer: User) -> Quest:
    """Begin the accepted assignment, inside the start window.

    The window is the Quest Giver's `start_by` plus the configured grace period.
    Past it the Adventurer has lost the assignment to the timeout worker, so
    starting is refused rather than allowed and then undone.
    """
    moment = timezone.now()
    with transaction.atomic():
        quest = _lock_quest(quest_id)
        require_transition(quest, START)
        application = _accepted_application(quest)
        _require_adventurer(application, adventurer)
        if _start_window_closed(quest, moment):
            raise ApiError(
                "ASSIGNMENT_START_TIMEOUT",
                "The assignment start window has closed.",
            )
        quest.status = QuestStatus.IN_PROGRESS
        quest.started_at = moment
        quest.save(update_fields=["status", "started_at"])
    return quest


def complete_quest(*, quest_id: uuid.UUID, adventurer: User) -> Quest:
    """Record that the Adventurer's evidence passed moderation.

    Completion opens the confirmation step and moves no money. The auto-release
    deadline is derived here, from the moment the work was accepted, so a later
    confirmation and the scheduled sweep cannot disagree about when the Quest
    Giver's silence becomes a release.
    """
    moment = timezone.now()
    with transaction.atomic():
        quest = _lock_quest(quest_id)
        require_transition(quest, COMPLETE)
        application = _accepted_application(quest)
        _require_adventurer(application, adventurer)
        quest.status = QuestStatus.COMPLETED
        quest.completed_at = moment
        quest.confirmation_deadline_at = moment + timedelta(hours=settings.AUTO_RELEASE_HOURS)
        quest.save(update_fields=["status", "completed_at", "confirmation_deadline_at"])
    return quest


# --- payment ------------------------------------------------------------------


def confirm_quest(*, quest_id: uuid.UUID, giver: User) -> Quest:
    """Confirm a completed quest and release its escrow to the Adventurer."""
    with transaction.atomic():
        quest = _lock_quest(quest_id)
        _require_giver(quest, giver)
        require_transition(quest, CONFIRM)
        return release_completed_quest(quest)


def release_completed_quest(quest: Quest) -> Quest:
    """Pay a completed quest and mark it paid.

    Confirmation and scheduled auto-release both call this, so the worker cannot
    drift from what the Quest Giver's confirmation does: one escrow release, one
    status change, in the caller's transaction. The caller holds the quest row
    lock, so a concurrent confirmation and sweep resolve the quest once. Once paid,
    all precise coordinates and location updates are purged permanently.
    """
    moment = timezone.now()
    application = _accepted_application(quest)
    release(quest_id=quest.id, adventurer=application.adventurer)
    quest.status = QuestStatus.PAID
    quest.paid_at = moment
    quest.save(update_fields=["status", "paid_at"])
    if hasattr(quest, "location") and quest.location is not None:
        quest.location.purge()
    quest.location_updates.all().delete()
    return quest


def auto_release_quests(*, now: datetime | None = None) -> int:
    """Pay every completed quest whose confirmation deadline has passed.

    Disabled by configuration it selects nothing, which is the switch the design
    keeps for a deployment that wants confirmation to stay manual. Every quest is
    released in its own transaction, so one failure cannot strand the batch.
    """
    if not settings.AUTO_RELEASE_ENABLED:
        return 0
    moment = now or timezone.now()
    return _sweep(
        Quest.objects.filter(
            status=QuestStatus.COMPLETED,
            confirmation_deadline_at__lte=moment,
        ).values_list("id", flat=True),
        lambda quest_id: _release_if_still_completed(quest_id),
    )


# --- cancellation -------------------------------------------------------------


def cancel_quest(*, quest_id: uuid.UUID, giver: User) -> Quest:
    """Cancel a quest before an Adventurer is accepted, and refund it in full.

    Every waiting application is closed as `cancelled_by_giver`, the outcome that
    says the applicant did not choose to leave, and the escrow returns to the
    Quest Giver with no commission line because no work was performed. A repeat
    call on an already cancelled quest is a no-op: the funds have already
    returned, and the refund's idempotency key forbids a second movement. Precise
    coordinates and location updates are purged permanently.
    """
    moment = timezone.now()
    with transaction.atomic():
        quest = _lock_quest(quest_id)
        _require_giver(quest, giver)
        if quest.status == QuestStatus.CANCELLED:
            return quest
        require_transition(quest, CANCEL)
        quest.applications.filter(status=ApplicationStatus.APPLIED).update(
            status=ApplicationStatus.CANCELLED_BY_GIVER, decided_at=moment
        )
        refund(quest_id=quest.id, reason=REFUND_QUEST_CANCELLED, idempotent=True)
        quest.status = QuestStatus.CANCELLED
        quest.cancelled_at = moment
        quest.save(update_fields=["status", "cancelled_at"])
        if hasattr(quest, "location") and quest.location is not None:
            quest.location.purge()
        quest.location_updates.all().delete()
    return quest


def cancel_assignment(*, quest_id: uuid.UUID, adventurer: User) -> Quest:
    """The accepted Adventurer withdraws from the assignment.

    Before the deadline the quest returns to `open` with its escrow still held,
    so another Adventurer can take it; after the deadline it expires and the
    escrow is refunded in full. In both branches the application is `withdrawn`,
    which is the stored event a later scoring pass reads as a failure to deliver.
    Positional updates from the departing Adventurer are deleted, and coordinates
    are purged if the quest expires.
    """
    moment = timezone.now()
    with transaction.atomic():
        quest = _lock_quest(quest_id)
        require_transition(quest, CANCEL_ASSIGNMENT)
        application = _accepted_application(quest)
        _require_adventurer(application, adventurer)
        application.status = ApplicationStatus.WITHDRAWN
        application.decided_at = moment
        application.save(update_fields=["status", "decided_at"])
        if quest.expires_at <= moment:
            refund(quest_id=quest.id, reason=REFUND_QUEST_EXPIRED)
            quest.status = QuestStatus.EXPIRED
            if hasattr(quest, "location") and quest.location is not None:
                quest.location.purge()
        else:
            quest.status = QuestStatus.OPEN
        quest.save(update_fields=["status"])
        quest.location_updates.all().delete()
    return quest


# --- expiry and timeout -------------------------------------------------------


def expire_unassigned_quest(*, quest_id: uuid.UUID, now: datetime | None = None) -> Quest:
    """Expire one quest no Adventurer ever held, and refund its escrow.

    An application that was never decided becomes `expired` with the quest: the
    applicant did not choose to leave, so the outcome is neutral rather than a
    mark against a reputation. Coordinates and location rows are deleted.
    """
    moment = now or timezone.now()
    with transaction.atomic():
        quest = _lock_quest(quest_id)
        require_transition(quest, EXPIRE_UNASSIGNED)
        quest.applications.filter(status=ApplicationStatus.APPLIED).update(
            status=ApplicationStatus.EXPIRED, decided_at=moment
        )
        refund(quest_id=quest.id, reason=REFUND_QUEST_EXPIRED)
        quest.status = QuestStatus.EXPIRED
        quest.save(update_fields=["status"])
        if hasattr(quest, "location") and quest.location is not None:
            quest.location.purge()
        quest.location_updates.all().delete()
    return quest


def timeout_assignment(*, quest_id: uuid.UUID, now: datetime | None = None) -> Quest:
    """Resolve one accepted quest whose Adventurer never started in time.

    Before the deadline the quest returns to `open` with the hold kept, so the
    Quest Giver keeps their quest and their committed funds; past the deadline it
    expires and the escrow is refunded. Either way the application becomes
    `timed_out`, the stored event that records an Adventurer holding an
    assignment and not delivering on it.
    """
    moment = now or timezone.now()
    with transaction.atomic():
        quest = _lock_quest(quest_id)
        require_transition(quest, TIMEOUT_ASSIGNMENT)
        application = _accepted_application(quest)
        application.status = ApplicationStatus.TIMED_OUT
        application.decided_at = moment
        application.save(update_fields=["status", "decided_at"])
        if quest.expires_at <= moment:
            refund(quest_id=quest.id, reason=REFUND_QUEST_EXPIRED)
            quest.status = QuestStatus.EXPIRED
            if hasattr(quest, "location") and quest.location is not None:
                quest.location.purge()
        else:
            quest.status = QuestStatus.OPEN
        quest.save(update_fields=["status"])
        quest.location_updates.all().delete()
    return quest


def expire_assigned_quest(*, quest_id: uuid.UUID, now: datetime | None = None) -> Quest:
    """Expire one quest whose live assignment outlived the deadline.

    This is the only movement that resolves a quest stuck with work under way
    past its deadline; without it a started quest whose Adventurer disappeared
    would hold escrow indefinitely. The application becomes `expired`, which
    records that an Adventurer held the assignment and did not deliver, and the
    escrow is refunded in full with no commission.
    """
    moment = now or timezone.now()
    with transaction.atomic():
        quest = _lock_quest(quest_id)
        require_transition(quest, EXPIRE_ASSIGNED)
        application = _accepted_application(quest)
        application.status = ApplicationStatus.EXPIRED
        application.decided_at = moment
        application.save(update_fields=["status", "decided_at"])
        refund(quest_id=quest.id, reason=REFUND_QUEST_EXPIRED)
        quest.status = QuestStatus.EXPIRED
        quest.save(update_fields=["status"])
        if hasattr(quest, "location") and quest.location is not None:
            quest.location.purge()
        quest.location_updates.all().delete()
    return quest


def expire_stale_quests(*, now: datetime | None = None) -> int:
    """Expire every unassigned quest whose deadline has passed."""
    moment = now or timezone.now()
    return _sweep(
        Quest.objects.filter(
            status__in=(QuestStatus.OPEN, QuestStatus.APPLIED),
            expires_at__lte=moment,
        ).values_list("id", flat=True),
        lambda quest_id: expire_unassigned_quest(quest_id=quest_id, now=moment),
    )


def timeout_stale_assignments(*, now: datetime | None = None) -> int:
    """Resolve every accepted quest whose start window has closed."""
    moment = now or timezone.now()
    closed_before = moment - timedelta(hours=settings.ASSIGNMENT_START_GRACE_HOURS)
    return _sweep(
        Quest.objects.filter(
            status=QuestStatus.ACCEPTED,
            start_by__lte=closed_before,
        ).values_list("id", flat=True),
        lambda quest_id: timeout_assignment(quest_id=quest_id, now=moment),
    )


def expire_stale_assignments(*, now: datetime | None = None) -> int:
    """Expire every live assignment whose quest deadline has passed.

    A quest whose start window has also closed is left to the assignment-timeout
    sweep, which owns that row: it resolves the quest as a timeout, and running
    both would expire and time out the same assignment.
    """
    moment = now or timezone.now()
    closed_before = moment - timedelta(hours=settings.ASSIGNMENT_START_GRACE_HOURS)
    overdue = Quest.objects.filter(expires_at__lte=moment).filter(
        Q(status=QuestStatus.IN_PROGRESS)
        | Q(status=QuestStatus.ACCEPTED, start_by__gt=closed_before)
    )
    return _sweep(
        overdue.values_list("id", flat=True),
        lambda quest_id: expire_assigned_quest(quest_id=quest_id, now=moment),
    )


# --- deletion -----------------------------------------------------------------


def delete_quest(*, quest_id: uuid.UUID, admin: User, reason: str) -> Quest:
    """An Admin soft-deletes a quest and returns whatever escrow it still holds.

    Refused while an Adventurer holds the assignment, because deleting then would
    destroy money owed for work already performed, which is dispute territory the
    platform does not adjudicate. The refund is driven by the hold's own state, so
    an already expired or cancelled quest moves nothing, and a repeat deletion is
    an idempotent replay that leaves the first result and the money where they
    are.
    """
    _require_admin(admin)
    moment = timezone.now()
    with transaction.atomic():
        quest = _lock_quest(quest_id)
        if quest.is_deleted:
            return quest
        require_transition(quest, DELETE)
        quest.applications.filter(status=ApplicationStatus.APPLIED).update(
            status=ApplicationStatus.CANCELLED_BY_ADMIN, decided_at=moment
        )
        refund(quest_id=quest.id, reason=REFUND_QUEST_DELETED, idempotent=True)
        quest.deleted_at = moment
        quest.deleted_by = admin
        quest.deletion_reason = reason
        quest.save(update_fields=["deleted_at", "deleted_by", "deletion_reason"])
        if hasattr(quest, "location") and quest.location is not None:
            quest.location.purge()
        quest.location_updates.all().delete()
    return quest


# --- helpers ------------------------------------------------------------------


def _release_if_still_completed(quest_id: uuid.UUID) -> None:
    """Release one quest the deadline sweep selected, unless a writer got there first."""
    with transaction.atomic():
        quest = _lock_quest(quest_id)
        if quest.status != QuestStatus.COMPLETED:
            return
        release_completed_quest(quest)


def _sweep(quest_ids: Iterable[uuid.UUID], transition: Callable[[uuid.UUID], object]) -> int:
    """Run one transition per quest and return how many were resolved.

    Each iteration is its own transaction, so a failure on one quest does not
    strand the rest of a batch. A quest that another writer resolved first no
    longer matches the sweep's filter and refuses its transition; that refusal is
    the skip, which is what makes re-running a sweep harmless.
    """
    resolved = 0
    for quest_id in quest_ids:
        try:
            transition(quest_id)
        except ApiError:
            continue
        resolved += 1
    return resolved


def _lock_quest(quest_id: uuid.UUID) -> Quest:
    """The quest row, locked for the rest of the caller's transaction."""
    try:
        return Quest.objects.select_for_update().get(pk=quest_id)
    except Quest.DoesNotExist as exc:
        raise ApiError("RESOURCE_NOT_FOUND", "No such quest.") from exc


def _lock_application(quest: Quest, application_id: uuid.UUID) -> QuestApplication:
    """One application of this quest, locked, or a not-found refusal."""
    try:
        return quest.applications.select_for_update().get(pk=application_id)
    except QuestApplication.DoesNotExist as exc:
        raise ApiError(
            "RESOURCE_NOT_FOUND",
            "No such application for this quest.",
        ) from exc


def _accepted_application(quest: Quest) -> QuestApplication:
    """The application that is the current assignment, locked.

    An assigned quest always has exactly one, so its absence means the row and
    its status disagree rather than that the caller asked for something missing.
    """
    application = (
        quest.applications.select_for_update().filter(status=ApplicationStatus.ACCEPTED).first()
    )
    if application is None:
        raise ApiError("INVALID_STATE", "The quest has no accepted assignment.")
    return application


def _start_window_closed(quest: Quest, moment: datetime) -> bool:
    """Whether the accepted Adventurer's start window has already closed."""
    return moment >= quest.start_by + timedelta(hours=settings.ASSIGNMENT_START_GRACE_HOURS)


def _require_active(user: User) -> None:
    """Refuse a suspended or banned account at the point money or work begins."""
    if user.account_status == AccountStatus.BANNED:
        raise ApiError("ACCOUNT_BANNED", "A banned account cannot act on a quest.")
    if user.account_status != AccountStatus.ACTIVE:
        raise ApiError("ACCOUNT_SUSPENDED", "A suspended account cannot act on a quest.")


def _require_verified(user: User) -> None:
    """Refuse an account that has not passed identity verification."""
    if user.verification_status != VerificationStatus.VERIFIED:
        raise ApiError(
            "ACCOUNT_NOT_VERIFIED",
            "Identity verification is required before using the quest lifecycle.",
        )


def _require_eligible(applicant: User) -> None:
    """Refuse an applicant who has since been sanctioned or un-verified."""
    if (
        applicant.account_status != AccountStatus.ACTIVE
        or applicant.verification_status != VerificationStatus.VERIFIED
    ):
        raise ApiError(
            "APPLICANT_NOT_ELIGIBLE",
            "This applicant is no longer eligible; choose another one.",
        )


def _require_giver(quest: Quest, user: User) -> None:
    """Refuse a caller who does not own the quest they are acting on."""
    if quest.quest_giver_id != user.pk:
        raise ApiError("FORBIDDEN_RESOURCE", "This is not the quest's Quest Giver.")


def _require_adventurer(application: QuestApplication, user: User) -> None:
    """Refuse a caller who is not the Adventurer of the current assignment."""
    if application.adventurer_id != user.pk:
        raise ApiError(
            "FORBIDDEN_RESOURCE",
            "This is not the Adventurer of the current assignment.",
        )


def _require_admin(user: User) -> None:
    """Refuse a caller who does not hold the Admin principal."""
    if not user.is_admin:
        raise ApiError("FORBIDDEN_ROLE", "This action is restricted to an Admin.")


# --- location tracking --------------------------------------------------------


def record_location_update(
    *,
    quest: Quest,
    user: User,
    latitude: float,
    longitude: float,
    accuracy_m: int | None = None,
    client_recorded_at: datetime | None = None,
    enforce_rate_limit: bool = True,
    now: datetime | None = None,
) -> tuple[LocationUpdate, int, datetime]:
    """Record one positional report from the Adventurer with monotonic sequence allocation.

    Enforces that location tracking is active only while the quest is in progress,
    applies the 3-second rate limit between updates, stamps a monotonic sequence
    watermark, and clamps client timestamps to a 2-minute skew window.
    """
    if quest.status != QuestStatus.IN_PROGRESS:
        raise ApiError(
            "LOCATION_TRACKING_INACTIVE",
            "Location tracking is active only while the quest is in progress.",
            on="write",
        )

    current_time = now or timezone.now()
    if enforce_rate_limit:
        last_update = (
            LocationUpdate.objects.filter(quest=quest, user=user).order_by("-recorded_at").first()
        )
        if last_update is not None and (current_time - last_update.recorded_at) < timedelta(
            seconds=3
        ):
            raise ApiError(
                "RATE_LIMITED",
                "Location updates are rate limited to one every 3 seconds.",
            )

    recorded_at = current_time
    if client_recorded_at is not None:
        if abs((current_time - client_recorded_at).total_seconds()) <= 120:
            recorded_at = client_recorded_at

    seq = allocate(LOCATION_SEQUENCE)[0]
    update = LocationUpdate.objects.create(
        quest=quest,
        user=user,
        point=Point(longitude, latitude, srid=4326),
        accuracy_m=accuracy_m,
        seq=seq,
        recorded_at=recorded_at,
    )
    return update, seq, recorded_at
