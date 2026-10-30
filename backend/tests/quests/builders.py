"""Builders shared by the quest transition suites.

The two suites drive the same lifecycle from different ends — the ordering path that
moves a quest to a paid assignment, and the outcomes that end it without one — and
both need a quest in a particular state with its money already held. The builders
that arrange those states live here once, so a change to how a quest is prepared
cannot make one suite disagree with the other about what "assigned" means.

Nothing here asserts. A builder that also checked would hide the assertion it
replaced.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from django.utils import timezone

from apps.accounts.models import User
from apps.escrow.services import hold
from apps.quests.models import (
    ApplicationStatus,
    Quest,
    QuestApplication,
    QuestCategory,
    QuestStatus,
)
from apps.quests.services import (
    publish_quest,
)
from apps.wallet.models import EventType, LedgerEntry, LedgerTransaction
from tests.factories import fund, make_quest, make_verified_user

PAYMENT = 50_000
NET = 45_000
COMMISSION = 5_000
_TITLE = "Collect a parcel from the campus post office"
_DESCRIPTION = "Please collect the small parcel and bring it to the library entrance."


def verified(email: str | None = None) -> User:
    """A verified, active account, which is what money and applications require."""
    return make_verified_user(email)


def ago(hours: float) -> datetime:
    """A moment `hours` in the past, for placing a quest window by hand."""
    return timezone.now() - timedelta(hours=hours)


def ahead(hours: float) -> datetime:
    """A moment `hours` in the future, for placing a quest window by hand."""
    return timezone.now() + timedelta(hours=hours)


def publish(giver: User, **overrides: Any) -> Quest:
    """Publish a valid quest as `giver`, with any field replaced by `overrides`."""
    fields: dict[str, Any] = {
        "giver": giver,
        "title": _TITLE,
        "description": _DESCRIPTION,
        "category": QuestCategory.DELIVER_OR_COLLECT,
        "payment_amount": PAYMENT,
        "minimum_level": 1,
        "start_by": ahead(2),
        "expires_at": ahead(48),
    }
    fields.update(overrides)
    return publish_quest(**fields)


def funded_quest(*, giver: User | None = None, payment: int = PAYMENT, **overrides: Any) -> Quest:
    """A funded quest with its escrow held, in `open` unless told otherwise.

    The hold goes through the escrow service, the same call publication makes, so
    the setup posts a real journal rather than a fixture the assertions could
    agree with for the wrong reason. `overrides` reach the row builder, so a test
    can place the quest's window wherever the transition it checks needs it.
    """
    giver = giver or verified()
    fund(giver, payment, key=f"top-up:{uuid.uuid4().hex}")
    quest: Quest = make_quest(giver=giver, payment_amount=payment, **overrides)
    hold(giver=giver, quest_id=quest.id, amount=payment)
    return quest


def assigned_quest(
    status: str = QuestStatus.ACCEPTED,
    *,
    giver: User | None = None,
    adventurer: User | None = None,
    payment: int = PAYMENT,
    **overrides: Any,
) -> tuple[Quest, QuestApplication]:
    """A funded quest with an accepted application, built row by row.

    Written directly rather than by driving publish, apply, and approve, because
    the deadline-dependent transitions cannot be reached through `apply`: it
    refuses a quest whose deadline has already passed, which is exactly the setup
    those transitions need. The timestamps a status requires are supplied here,
    so the schema's own invariants still hold.
    """
    moment = timezone.now()
    giver = giver or verified()
    adventurer = adventurer or verified()
    stamps: dict[str, Any] = {}
    assigned = (
        QuestStatus.ACCEPTED,
        QuestStatus.IN_PROGRESS,
        QuestStatus.COMPLETED,
        QuestStatus.PAID,
    )
    if status in assigned:
        stamps["accepted_at"] = moment
    if status in (QuestStatus.IN_PROGRESS, QuestStatus.COMPLETED, QuestStatus.PAID):
        stamps["started_at"] = moment
    if status in (QuestStatus.COMPLETED, QuestStatus.PAID):
        stamps["completed_at"] = moment
        stamps["confirmation_deadline_at"] = moment + timedelta(hours=24)
    if status == QuestStatus.PAID:
        stamps["paid_at"] = moment
    quest = funded_quest(giver=giver, payment=payment, status=status, **stamps, **overrides)
    application = QuestApplication.objects.create(
        quest=quest,
        adventurer=adventurer,
        status=ApplicationStatus.ACCEPTED,
        decided_at=moment,
    )
    return quest, application


def pending_application(quest: Quest, adventurer: User) -> QuestApplication:
    """An undecided application, for a quest already placed past its deadline."""
    return QuestApplication.objects.create(quest=quest, adventurer=adventurer)


def refund_journals(quest: Quest) -> int:
    """How many refund journals exist for one quest, which must never exceed one."""
    return LedgerTransaction.objects.filter(
        event_type=EventType.ESCROW_REFUND, reference_id=quest.id
    ).count()


def ledger_shape(quest: Quest) -> list[tuple[str, str, int]]:
    """The (event, direction, amount) shape of every journal posted for one quest."""
    entries = LedgerEntry.objects.filter(transaction__reference_id=quest.id).select_related(
        "transaction"
    )
    return sorted(
        (entry.transaction.event_type, entry.direction, entry.amount) for entry in entries
    )
