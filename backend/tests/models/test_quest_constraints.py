"""Database invariant tests for quests, their location, and applications.

Every rule here is asserted against the schema rather than against request
validation: a check that lives only in Python can be bypassed by a queryset
update, a management command, a worker, or a second code path, and the rules
below are the ones that keep money and identity coherent when that happens.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from django.contrib.gis.geos import GEOSGeometry, Point
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.utils import timezone

from apps.accounts.models import User
from apps.escrow.models import EscrowHold
from apps.quests.models import (
    LOCATION_SEQUENCE,
    MAX_QUEST_PAYMENT,
    MIN_QUEST_PAYMENT,
    ApplicationStatus,
    LocationUpdate,
    Quest,
    QuestApplication,
    QuestCategory,
    QuestLocation,
    QuestStatus,
)
from config.sequences import allocate
from tests.assertions import assert_row_refused
from tests.factories import make_user


def _point() -> Point:
    """Return a coordinate inside the campus area the MVP targets."""
    return Point(110.378112, -7.770981, srid=4326)


def _fuzzy_area() -> GEOSGeometry:
    """Return a polygon standing in for the derived fuzzy area."""
    return _point().buffer(0.005)


def make_quest(
    giver: User | None = None,
    *,
    status: str = QuestStatus.OPEN,
    payment_amount: int = 50_000,
    minimum_level: int = 1,
    title: str = "Collect a package from the Depok campus post office",
    description: str = "Please collect a small parcel and bring it to the library.",
    category: str = QuestCategory.DELIVER_OR_COLLECT,
    start_by: object | None = None,
    expires_at: object | None = None,
    created_at: object | None = None,
    **overrides: object,
) -> Quest:
    """Create one quest row, overriding any field a test needs to break."""
    now = timezone.now()
    values: dict[str, object] = {
        "quest_giver": giver or make_user(f"giver-{uuid.uuid4().hex[:8]}@example.com"),
        "title": title,
        "description": description,
        "category": category,
        "payment_amount": payment_amount,
        "minimum_level": minimum_level,
        "status": status,
        "start_by": start_by or now + timedelta(hours=2),
        "expires_at": expires_at or now + timedelta(days=2),
    }
    if created_at is not None:
        values["created_at"] = created_at
    values.update(overrides)
    return Quest.objects.create(**values)


def make_location(quest: Quest, **overrides: object) -> QuestLocation:
    """Create the single location row that belongs to `quest`."""
    values: dict[str, object] = {
        "quest": quest,
        "precise_point": _point(),
        "fuzzy_area": _fuzzy_area(),
    }
    values.update(overrides)
    return QuestLocation.objects.create(**values)


def make_application(
    quest: Quest,
    adventurer: User | None = None,
    *,
    status: str = ApplicationStatus.APPLIED,
    **overrides: object,
) -> QuestApplication:
    """Create one application against `quest`."""
    now = timezone.now()
    values: dict[str, object] = {
        "quest": quest,
        "adventurer": adventurer or make_user(f"hero-{uuid.uuid4().hex[:8]}@example.com"),
        "status": status,
        "applied_at": now,
        "decided_at": None if status == ApplicationStatus.APPLIED else now,
    }
    values.update(overrides)
    return QuestApplication.objects.create(**values)


# --- quest status and category vocabularies ----------------------------------


@pytest.mark.django_db
def test_a_new_quest_is_open_and_stamped() -> None:
    """Publication is the only way a quest row exists, so it starts open."""
    quest = make_quest()

    assert quest.status == QuestStatus.OPEN
    assert quest.created_at is not None
    assert quest.deleted_at is None


@pytest.mark.django_db
def test_an_unknown_quest_status_isassert_row_refused() -> None:
    """The status vocabulary is closed; `draft` is never persisted."""
    assert_row_refused(make_quest, status="draft")


def timestamps_for(status: str) -> dict[str, Any]:
    """Return the timestamps a status requires, measured from now.

    A quest cannot be in a terminal money state without the moment that state was
    reached, so storing the status alone is refused by the schema rather than
    accepted and left unauditable. Built per call rather than at import time, so
    the values are as fresh as the row they are written to.
    """
    now = timezone.now()
    completed = {
        "completed_at": now,
        "confirmation_deadline_at": now + timedelta(hours=24),
    }
    if status == QuestStatus.COMPLETED:
        return completed
    if status == QuestStatus.PAID:
        return {**completed, "paid_at": now}
    if status == QuestStatus.CANCELLED:
        return {"cancelled_at": now}
    return {}


@pytest.mark.django_db
@pytest.mark.parametrize("status", list(QuestStatus.values))
def test_every_published_quest_status_is_accepted(status: str) -> None:
    """All eight statuses the state machine names are storable."""
    quest = make_quest(status=status, **timestamps_for(status))

    assert quest.status == status


@pytest.mark.django_db
def test_an_unknown_category_isassert_row_refused() -> None:
    """Prohibited activity is caught by moderation, never by a new category."""
    assert_row_refused(make_quest, category="smuggle_contraband")


@pytest.mark.django_db
@pytest.mark.parametrize("category", list(QuestCategory.values))
def test_every_category_is_accepted(category: str) -> None:
    """The seven permitted categories are exactly the ones that store."""
    assert make_quest(category=category).category == category


# --- payment and level bounds ------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("amount", [MIN_QUEST_PAYMENT, MAX_QUEST_PAYMENT, 50_000])
def test_a_payment_inside_the_range_is_accepted(amount: int) -> None:
    """The boundaries themselves are valid payments, not off-by-one refusals."""
    assert make_quest(payment_amount=amount).payment_amount == amount


@pytest.mark.django_db
@pytest.mark.parametrize("amount", [MIN_QUEST_PAYMENT - 1, 0, -50_000, MAX_QUEST_PAYMENT + 1])
def test_a_payment_outside_the_range_isassert_row_refused(amount: int) -> None:
    """A nonsense payment would lock escrow for nothing or overpay a stranger."""
    assert_row_refused(make_quest, payment_amount=amount)


@pytest.mark.django_db
@pytest.mark.parametrize("level", [0, 51, -1])
def test_a_minimum_level_outside_the_range_isassert_row_refused(level: int) -> None:
    """Levels run from 1 to 50, so a requirement outside that cannot be met."""
    assert_row_refused(make_quest, minimum_level=level)


# --- deadlines ---------------------------------------------------------------


@pytest.mark.django_db
def test_a_start_deadline_after_the_quest_deadline_isassert_row_refused() -> None:
    """Work that may begin after the quest ends could never be performed."""
    now = timezone.now()
    assert_row_refused(
        make_quest,
        start_by=now + timedelta(days=3),
        expires_at=now + timedelta(days=2),
    )


@pytest.mark.django_db
def test_a_deadline_less_than_an_hour_away_isassert_row_refused() -> None:
    """An instant deadline would expire before anyone could reach it."""
    now = timezone.now()
    assert_row_refused(
        make_quest,
        start_by=now + timedelta(minutes=10),
        expires_at=now + timedelta(minutes=30),
        created_at=now,
    )


@pytest.mark.django_db
def test_a_deadline_beyond_the_window_isassert_row_refused() -> None:
    """Escrow held for months would tie up a student's money indefinitely."""
    now = timezone.now()
    assert_row_refused(
        make_quest,
        start_by=now + timedelta(days=1),
        expires_at=now + timedelta(days=20),
        created_at=now,
    )


@pytest.mark.django_db
def test_a_deadline_at_both_window_edges_is_accepted() -> None:
    """One hour and fourteen days are inside the window, not outside it."""
    now = timezone.now()
    short = make_quest(
        start_by=now + timedelta(minutes=5),
        expires_at=now + timedelta(hours=1, minutes=5),
        created_at=now,
    )
    long = make_quest(
        start_by=now + timedelta(days=1),
        expires_at=now + timedelta(days=13, hours=23),
        created_at=now,
    )

    assert short.expires_at is not None
    assert long.expires_at is not None


# --- status timestamps -------------------------------------------------------


@pytest.mark.django_db
def test_a_paid_quest_records_when_it_was_paid() -> None:
    """`paid` is terminal, so the timestamp that proves it is mandatory."""
    now = timezone.now()
    quest = make_quest(
        status=QuestStatus.PAID,
        completed_at=now - timedelta(hours=2),
        confirmation_deadline_at=now + timedelta(hours=22),
        paid_at=now,
    )

    assert quest.paid_at == now


@pytest.mark.django_db
def test_a_paid_status_without_a_payment_timestamp_isassert_row_refused() -> None:
    """Money released without a recorded moment cannot be audited."""
    assert_row_refused(make_quest, status=QuestStatus.PAID)


@pytest.mark.django_db
def test_a_payment_timestamp_on_an_unpaid_quest_isassert_row_refused() -> None:
    """The reverse is equally false: no release may be claimed that did not happen."""
    assert_row_refused(make_quest, status=QuestStatus.OPEN, paid_at=timezone.now())


@pytest.mark.django_db
def test_a_completed_quest_carries_its_confirmation_deadline() -> None:
    """The auto-release deadline is derived from completion and must exist with it."""
    now = timezone.now()
    quest = make_quest(
        status=QuestStatus.COMPLETED,
        completed_at=now,
        confirmation_deadline_at=now + timedelta(hours=24),
    )

    assert quest.confirmation_deadline_at is not None


@pytest.mark.django_db
def test_a_completion_timestamp_without_a_deadline_isassert_row_refused() -> None:
    """A completed quest with no auto-release deadline would hold escrow forever."""
    assert_row_refused(make_quest, status=QuestStatus.COMPLETED, completed_at=timezone.now())


@pytest.mark.django_db
def test_a_cancelled_quest_records_when_it_was_cancelled() -> None:
    """Cancellation refunds escrow, so the moment it happened is part of the record."""
    now = timezone.now()
    assert make_quest(status=QuestStatus.CANCELLED, cancelled_at=now).cancelled_at == now


@pytest.mark.django_db
def test_a_cancelled_status_without_a_timestamp_isassert_row_refused() -> None:
    """A refund with no recorded cancellation time is unauditable."""
    assert_row_refused(make_quest, status=QuestStatus.CANCELLED)


@pytest.mark.django_db
def test_reopening_keeps_the_earlier_assignment_timestamps() -> None:
    """An assignment that ended leaves its history behind.

    A quest that was accepted and then reopened has an `accepted_at` while its
    status is `open`, so the timestamps of past assignments are deliberately not
    constrained by the current status.
    """
    now = timezone.now()
    quest = make_quest(status=QuestStatus.OPEN, accepted_at=now - timedelta(hours=1))

    assert quest.accepted_at is not None


# --- soft deletion -----------------------------------------------------------


@pytest.mark.django_db
def test_a_deletion_records_who_deleted_it_and_why() -> None:
    """All three deletion fields arrive together or none of them do."""
    admin = make_user(f"admin-{uuid.uuid4().hex[:8]}@example.com", role="admin")
    quest = make_quest(
        status=QuestStatus.CANCELLED,
        cancelled_at=timezone.now(),
        deleted_at=timezone.now(),
        deleted_by=admin,
        deletion_reason="Duplicate posting of the same errand.",
    )

    assert quest.deleted_at is not None
    assert quest.deleted_by_id == admin.id


@pytest.mark.django_db
def test_a_deletion_without_a_reason_isassert_row_refused() -> None:
    """An unexplained deletion cannot be reviewed later."""
    assert_row_refused(make_quest, deleted_at=timezone.now())


# --- quest location ----------------------------------------------------------


@pytest.mark.django_db
def test_a_quest_has_exactly_one_location_row() -> None:
    """Two location rows for one quest would make the fuzzy area ambiguous."""
    quest = make_quest()
    make_location(quest)

    assert_row_refused(make_location, quest)


@pytest.mark.django_db
def test_a_precise_point_without_a_fuzzy_area_isassert_row_refused() -> None:
    """Both representations are written at publication and purged together.

    A precise point with no fuzzy area would be visible to nobody in the Guild,
    and a fuzzy area with no point would advertise a quest nobody can perform.
    """
    quest = make_quest()

    assert_row_refused(make_location, quest, fuzzy_area=None)


@pytest.mark.django_db
def test_purging_removes_both_representations() -> None:
    """A terminal transition deletes the coordinates rather than hiding them."""
    quest = make_quest()
    location = make_location(quest)

    location.purge()

    location.refresh_from_db()
    assert location.precise_point is None
    assert location.fuzzy_area is None
    assert location.is_purged is True


@pytest.mark.django_db
def test_a_location_label_is_optional_and_bounded() -> None:
    """The label is a human-readable area name shown with the fuzzy location."""
    quest = make_quest()
    location = make_location(quest, label="Depok, Sleman (approximate area)")

    assert location.label == "Depok, Sleman (approximate area)"
    assert_row_refused(make_location, make_quest(), label="x" * 121)


# --- location updates --------------------------------------------------------


@pytest.mark.django_db
def test_location_updates_are_ordered_by_a_monotonic_sequence() -> None:
    """The sequence is the polling watermark, so it can never repeat or go back."""
    quest = make_quest()
    adventurer = make_user(f"tracker-{uuid.uuid4().hex[:8]}@example.com")
    first, second = allocate(LOCATION_SEQUENCE, 2)

    LocationUpdate.objects.create(
        quest=quest, user=adventurer, point=_point(), seq=first, recorded_at=timezone.now()
    )
    LocationUpdate.objects.create(
        quest=quest, user=adventurer, point=_point(), seq=second, recorded_at=timezone.now()
    )

    assert second > first
    assert [row.seq for row in LocationUpdate.objects.filter(quest=quest)] == [first, second]


@pytest.mark.django_db
def test_a_repeated_sequence_for_one_quest_isassert_row_refused() -> None:
    """A duplicated watermark would let a poller skip or replay a position."""
    quest = make_quest()
    adventurer = make_user(f"dup-{uuid.uuid4().hex[:8]}@example.com")
    seq = allocate(LOCATION_SEQUENCE)[0]
    LocationUpdate.objects.create(
        quest=quest, user=adventurer, point=_point(), seq=seq, recorded_at=timezone.now()
    )

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            LocationUpdate.objects.create(
                quest=quest, user=adventurer, point=_point(), seq=seq, recorded_at=timezone.now()
            )


@pytest.mark.django_db
def test_an_implausible_device_accuracy_isassert_row_refused() -> None:
    """Accuracy is stored for quality assessment, so a nonsense value is noise."""
    quest = make_quest()
    adventurer = make_user(f"accuracy-{uuid.uuid4().hex[:8]}@example.com")

    assert_row_refused(
        LocationUpdate.objects.create,
        quest=quest,
        user=adventurer,
        point=_point(),
        seq=allocate(LOCATION_SEQUENCE)[0],
        recorded_at=timezone.now(),
        accuracy_m=-5,
    )


@pytest.mark.django_db
def test_updates_disappear_with_the_quest() -> None:
    """Positional history is ephemeral and never outlives the quest."""
    quest = make_quest()
    adventurer = make_user(f"cascade-{uuid.uuid4().hex[:8]}@example.com")
    LocationUpdate.objects.create(
        quest=quest,
        user=adventurer,
        point=_point(),
        seq=allocate(LOCATION_SEQUENCE)[0],
        recorded_at=timezone.now(),
    )

    quest.delete()

    assert LocationUpdate.objects.count() == 0


# --- applications ------------------------------------------------------------


@pytest.mark.django_db
def test_an_adventurer_holds_at_most_one_live_application_per_quest() -> None:
    """A second pending application would occupy two slots for one person."""
    quest = make_quest()
    adventurer = make_user(f"twice-{uuid.uuid4().hex[:8]}@example.com")
    make_application(quest, adventurer)

    assert_row_refused(make_application, quest, adventurer)


@pytest.mark.django_db
def test_a_rejected_adventurer_may_apply_again() -> None:
    """Only a live application blocks a new one; a decision frees the applicant."""
    quest = make_quest()
    adventurer = make_user(f"again-{uuid.uuid4().hex[:8]}@example.com")
    make_application(quest, adventurer, status=ApplicationStatus.REJECTED)

    fresh = make_application(quest, adventurer)

    assert fresh.status == ApplicationStatus.APPLIED


@pytest.mark.django_db
def test_several_adventurers_may_apply_to_one_quest() -> None:
    """Selecting one applicant is atomic precisely because several may wait."""
    quest = make_quest()

    first = make_application(quest)
    second = make_application(quest)

    assert first.id != second.id
    assert quest.applications.count() == 2


@pytest.mark.django_db
def test_a_quest_has_at_most_one_accepted_application() -> None:
    """Two accepted Adventurers would split one escrow hold between them."""
    quest = make_quest()
    make_application(quest, status=ApplicationStatus.ACCEPTED)

    assert_row_refused(make_application, quest, status=ApplicationStatus.ACCEPTED)


@pytest.mark.django_db
def test_an_undecided_application_has_no_decision_time() -> None:
    """`decided_at` exists exactly when a decision does."""
    quest = make_quest()

    assert_row_refused(make_application, quest, decided_at=timezone.now())


@pytest.mark.django_db
def test_a_decided_application_records_when_it_was_decided() -> None:
    """A decision without a timestamp cannot be ordered against the others."""
    quest = make_quest()

    assert_row_refused(make_application, quest, status=ApplicationStatus.REJECTED, decided_at=None)


@pytest.mark.django_db
@pytest.mark.parametrize("status", list(ApplicationStatus.values))
def test_every_application_status_is_storable(status: str) -> None:
    """The vocabulary includes the timeout outcome the workers write."""
    quest = make_quest()
    application = make_application(quest, status=status)

    assert application.status == status


@pytest.mark.django_db
def test_an_unknown_application_status_isassert_row_refused() -> None:
    """A status outside the vocabulary would be invisible to every filter."""
    assert_row_refused(make_application, make_quest(), status="maybe")


@pytest.mark.django_db
def test_an_application_outlives_its_applicant_being_deleted() -> None:
    """Reputation counts read application rows, so they are protected."""
    quest = make_quest()
    adventurer = make_user(f"protect-{uuid.uuid4().hex[:8]}@example.com")
    make_application(quest, adventurer)

    with pytest.raises(ProtectedError):
        adventurer.delete()


# --- the escrow hold now points at a real quest ------------------------------


@pytest.mark.django_db
def test_an_escrow_hold_must_reference_an_existing_quest() -> None:
    """The hold and the quest are one fact in two tables, so the link is enforced."""
    from apps.wallet.ledger import user_available_account

    giver = make_user(f"funded-{uuid.uuid4().hex[:8]}@example.com")
    account = user_available_account(giver)
    with connection.cursor() as cursor:
        # Django creates foreign keys as deferred, so a violation surfaces at
        # commit rather than at insert. Asking for immediate checking is what
        # makes the constraint observable inside one test transaction, and it
        # changes nothing about how the schema is written.
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            EscrowHold.objects.create(
                quest_id=uuid.uuid4(),
                giver=giver,
                ledger_account=account,
                amount=50_000,
            )


@pytest.mark.django_db
def test_a_quest_keeps_at_most_one_escrow_hold() -> None:
    """One quest, one hold: a second would mean money committed twice."""
    from apps.wallet.ledger import escrow_account

    quest = make_quest()
    account = escrow_account(quest.id, giver=quest.quest_giver)
    EscrowHold.objects.create(
        quest_id=quest.id, giver=quest.quest_giver, ledger_account=account, amount=50_000
    )

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            EscrowHold.objects.create(
                quest_id=quest.id, giver=quest.quest_giver, ledger_account=account, amount=50_000
            )
