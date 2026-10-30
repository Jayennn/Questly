"""The ways a quest ends without being paid: withdrawal, expiry, timeout, cancellation.

These are the paths where escrow has to come back, exactly once, and where an
Adventurer's failure to deliver is recorded as the application's terminal status
rather than as a score — the score is computed elsewhere from that stored event. The
suite asserts the money every time, because returning it twice is indistinguishable
from returning it once unless the journals are counted.
"""

from __future__ import annotations

from typing import Any

import pytest

from apps.accounts.exceptions import ApiError
from apps.escrow.models import EscrowHold, EscrowStatus
from apps.quests.models import (
    ApplicationStatus,
    QuestStatus,
)
from apps.quests.services import (
    apply_to_quest,
    approve_application,
    cancel_assignment,
    cancel_quest,
    complete_quest,
    confirm_quest,
    delete_quest,
    expire_assigned_quest,
    expire_stale_assignments,
    expire_stale_quests,
    expire_unassigned_quest,
    start_work,
    timeout_assignment,
    timeout_stale_assignments,
)
from apps.wallet.ledger import (
    account_balance,
    commission_account,
    user_available_account,
)
from tests.escrow.ledger_assertions import assert_money_is_conserved
from tests.factories import fund, make_admin
from tests.quests.builders import (
    COMMISSION,
    NET,
    PAYMENT,
    ago,
    ahead,
    assigned_quest,
    funded_quest,
    pending_application,
    publish,
    refund_journals,
    verified,
)

# --- withdrawing -----------------------------------------------------------


@pytest.mark.django_db
def test_withdrawing_before_the_deadline_reopens_the_quest_and_keeps_the_hold() -> None:
    """A withdrawal inside the deadline reopens the quest with its money still held."""
    quest, application = assigned_quest(QuestStatus.IN_PROGRESS)

    reopened = cancel_assignment(quest_id=quest.id, adventurer=application.adventurer)

    application.refresh_from_db()
    assert reopened.status == QuestStatus.OPEN
    assert application.status == ApplicationStatus.WITHDRAWN
    assert EscrowHold.objects.get(quest_id=quest.id).status == EscrowStatus.HELD
    assert account_balance(user_available_account(quest.quest_giver)) == 0
    assert_money_is_conserved()


@pytest.mark.django_db
def test_withdrawing_after_the_deadline_expires_the_quest_and_refunds_it() -> None:
    """A withdrawal past the deadline expires the quest and returns the funds."""
    quest, application = assigned_quest(
        QuestStatus.IN_PROGRESS, created_at=ago(8), start_by=ago(7), expires_at=ago(1)
    )

    expired = cancel_assignment(quest_id=quest.id, adventurer=application.adventurer)

    application.refresh_from_db()
    assert expired.status == QuestStatus.EXPIRED
    assert application.status == ApplicationStatus.WITHDRAWN
    assert EscrowHold.objects.get(quest_id=quest.id).status == EscrowStatus.REFUNDED
    assert account_balance(user_available_account(quest.quest_giver)) == PAYMENT
    assert_money_is_conserved()


@pytest.mark.django_db
def test_withdrawing_from_an_assignment_that_is_not_live_is_refused() -> None:
    """Only the Adventurer of a live assignment can withdraw from it."""
    quest = funded_quest()

    with pytest.raises(ApiError) as caught:
        cancel_assignment(quest_id=quest.id, adventurer=verified())

    assert caught.value.code == "QUEST_NOT_CANCELLABLE_BY_ADVENTURER"


@pytest.mark.django_db
def test_withdrawing_requires_the_assigned_adventurer() -> None:
    """A stranger cannot withdraw from someone else's assignment."""
    quest, _application = assigned_quest(QuestStatus.ACCEPTED)

    with pytest.raises(ApiError) as caught:
        cancel_assignment(quest_id=quest.id, adventurer=verified("stranger@example.com"))

    assert caught.value.code == "FORBIDDEN_RESOURCE"


# --- unassigned expiry ----------------------------------------------------


@pytest.mark.django_db
def test_expiry_covers_both_open_and_applied_quests() -> None:
    """A deadline ends an open quest and a quest under review alike."""
    window: dict[str, Any] = {"created_at": ago(6), "start_by": ago(5), "expires_at": ago(1)}
    open_quest = funded_quest(**window)
    applied_quest = funded_quest(status=QuestStatus.APPLIED, **window)
    pending = pending_application(applied_quest, verified("pending@example.com"))

    expired = expire_stale_quests()

    open_quest.refresh_from_db()
    applied_quest.refresh_from_db()
    pending.refresh_from_db()
    assert expired == 2
    assert open_quest.status == QuestStatus.EXPIRED
    assert applied_quest.status == QuestStatus.EXPIRED
    assert pending.status == ApplicationStatus.EXPIRED
    assert pending.decided_at is not None
    assert EscrowHold.objects.get(quest_id=applied_quest.id).status == EscrowStatus.REFUNDED
    assert_money_is_conserved()


@pytest.mark.django_db
def test_expiring_a_quest_an_adventurer_holds_is_refused() -> None:
    """An unassigned expiry cannot touch a quest that has an assignment."""
    quest, _application = assigned_quest(QuestStatus.ACCEPTED)

    with pytest.raises(ApiError) as caught:
        expire_unassigned_quest(quest_id=quest.id)

    assert caught.value.code == "INVALID_STATE"


# --- assignment timeout ---------------------------------------------------


@pytest.mark.django_db
def test_assignment_timeout_reopens_a_quest_inside_its_deadline() -> None:
    """An Adventurer who never starts loses the assignment while the quest lives on."""
    quest, application = assigned_quest(
        QuestStatus.ACCEPTED, created_at=ago(6), start_by=ago(5), expires_at=ahead(10)
    )

    resolved = timeout_stale_assignments()

    quest.refresh_from_db()
    application.refresh_from_db()
    assert resolved == 1
    assert quest.status == QuestStatus.OPEN
    assert application.status == ApplicationStatus.TIMED_OUT
    assert EscrowHold.objects.get(quest_id=quest.id).status == EscrowStatus.HELD
    assert_money_is_conserved()


@pytest.mark.django_db
def test_assignment_timeout_expires_a_quest_past_its_deadline() -> None:
    """With the deadline already gone, the timeout expires the quest and refunds it."""
    quest, application = assigned_quest(
        QuestStatus.ACCEPTED, created_at=ago(8), start_by=ago(6), expires_at=ago(2)
    )

    resolved = timeout_stale_assignments()

    quest.refresh_from_db()
    application.refresh_from_db()
    assert resolved == 1
    assert quest.status == QuestStatus.EXPIRED
    assert application.status == ApplicationStatus.TIMED_OUT
    assert EscrowHold.objects.get(quest_id=quest.id).status == EscrowStatus.REFUNDED
    assert_money_is_conserved()


@pytest.mark.django_db
def test_timing_out_a_quest_that_is_not_accepted_is_refused() -> None:
    """A quest that is not accepted cannot time out."""
    quest, _application = assigned_quest(QuestStatus.IN_PROGRESS)

    with pytest.raises(ApiError) as caught:
        timeout_assignment(quest_id=quest.id)

    assert caught.value.code == "INVALID_STATE"


# --- assigned deadline expiry ---------------------------------------------


@pytest.mark.django_db
def test_deadline_sweep_expires_a_started_quest_past_its_deadline() -> None:
    """A started quest whose Adventurer disappeared is expired and refunded."""
    quest, application = assigned_quest(
        QuestStatus.IN_PROGRESS, created_at=ago(8), start_by=ago(7), expires_at=ago(1)
    )

    resolved = expire_stale_assignments()

    quest.refresh_from_db()
    application.refresh_from_db()
    assert resolved == 1
    assert quest.status == QuestStatus.EXPIRED
    assert application.status == ApplicationStatus.EXPIRED
    assert EscrowHold.objects.get(quest_id=quest.id).status == EscrowStatus.REFUNDED
    assert account_balance(user_available_account(quest.quest_giver)) == PAYMENT
    assert_money_is_conserved()


@pytest.mark.django_db
def test_deadline_sweep_leaves_a_quest_the_timeout_owns() -> None:
    """A quest whose start window has closed is resolved by the timeout, not twice."""
    quest, _application = assigned_quest(
        QuestStatus.ACCEPTED, created_at=ago(8), start_by=ago(7), expires_at=ago(1)
    )

    resolved = expire_stale_assignments()

    quest.refresh_from_db()
    assert resolved == 0
    assert quest.status == QuestStatus.ACCEPTED


@pytest.mark.django_db
def test_expiring_a_quest_without_a_live_assignment_is_refused() -> None:
    """The assigned-deadline transition needs an assignment to resolve."""
    quest = funded_quest()

    with pytest.raises(ApiError) as caught:
        expire_assigned_quest(quest_id=quest.id)

    assert caught.value.code == "INVALID_STATE"


# --- cancelling -----------------------------------------------------------


@pytest.mark.django_db
def test_cancelling_closes_every_pending_application_and_refunds_the_giver() -> None:
    """Cancellation closes the undecided applications and returns the escrow once."""
    quest = funded_quest()
    giver = quest.quest_giver
    first = apply_to_quest(quest_id=quest.id, adventurer=verified("first@example.com"))
    second = apply_to_quest(quest_id=quest.id, adventurer=verified("second@example.com"))

    cancelled = cancel_quest(quest_id=quest.id, giver=giver)

    first.refresh_from_db()
    second.refresh_from_db()
    assert cancelled.status == QuestStatus.CANCELLED
    assert cancelled.cancelled_at is not None
    assert first.status == ApplicationStatus.CANCELLED_BY_GIVER
    assert second.status == ApplicationStatus.CANCELLED_BY_GIVER
    assert EscrowHold.objects.get(quest_id=quest.id).status == EscrowStatus.REFUNDED
    assert account_balance(user_available_account(giver)) == PAYMENT
    assert refund_journals(quest) == 1
    assert_money_is_conserved()


@pytest.mark.django_db
def test_cancelling_twice_refunds_only_once() -> None:
    """A repeated cancellation is a no-op, so the money comes back exactly once."""
    quest = funded_quest()
    giver = quest.quest_giver
    cancel_quest(quest_id=quest.id, giver=giver)

    repeated = cancel_quest(quest_id=quest.id, giver=giver)

    assert repeated.status == QuestStatus.CANCELLED
    assert repeated.cancelled_at is not None
    assert refund_journals(quest) == 1
    assert account_balance(user_available_account(giver)) == PAYMENT
    assert_money_is_conserved()


@pytest.mark.django_db
def test_cancelling_a_quest_an_adventurer_holds_is_refused() -> None:
    """Once an Adventurer is accepted the Quest Giver cannot cancel unilaterally."""
    quest, _application = assigned_quest(QuestStatus.ACCEPTED)

    with pytest.raises(ApiError) as caught:
        cancel_quest(quest_id=quest.id, giver=quest.quest_giver)

    assert caught.value.code == "QUEST_NOT_CANCELLABLE"


@pytest.mark.django_db
def test_cancelling_requires_the_quest_giver() -> None:
    """A stranger cannot cancel someone else's quest."""
    quest = funded_quest()

    with pytest.raises(ApiError) as caught:
        cancel_quest(quest_id=quest.id, giver=verified("stranger@example.com"))

    assert caught.value.code == "FORBIDDEN_RESOURCE"


# --- admin deletion -------------------------------------------------------


@pytest.mark.django_db
def test_deleting_a_held_quest_refunds_it_and_soft_deletes_it() -> None:
    """An Admin deletion returns the escrow, closes applicants, and keeps the row."""
    quest = funded_quest()
    giver = quest.quest_giver
    pending = apply_to_quest(quest_id=quest.id, adventurer=verified("pending@example.com"))
    admin = make_admin()

    deleted = delete_quest(quest_id=quest.id, admin=admin, reason="Reported and removed.")

    pending.refresh_from_db()
    assert deleted.is_deleted
    assert deleted.deleted_by == admin
    assert deleted.deletion_reason == "Reported and removed."
    assert pending.status == ApplicationStatus.CANCELLED_BY_ADMIN
    assert EscrowHold.objects.get(quest_id=quest.id).status == EscrowStatus.REFUNDED
    assert account_balance(user_available_account(giver)) == PAYMENT
    assert refund_journals(quest) == 1
    assert_money_is_conserved()


@pytest.mark.django_db
def test_deleting_an_expired_quest_moves_no_money() -> None:
    """An already refunded hold produces no second movement on deletion."""
    window: dict[str, Any] = {"created_at": ago(6), "start_by": ago(5), "expires_at": ago(1)}
    quest = funded_quest(**window)
    giver = quest.quest_giver
    expire_stale_quests()
    quest.refresh_from_db()
    refunded_balance = account_balance(user_available_account(giver))

    delete_quest(quest_id=quest.id, admin=make_admin(), reason="Clean up.")

    assert account_balance(user_available_account(giver)) == refunded_balance
    assert refund_journals(quest) == 1
    assert_money_is_conserved()


@pytest.mark.django_db
def test_deleting_a_quest_an_adventurer_holds_is_refused() -> None:
    """A quest with work in flight is not deletable, and nothing is written."""
    quest, _application = assigned_quest(QuestStatus.ACCEPTED)

    with pytest.raises(ApiError) as caught:
        delete_quest(quest_id=quest.id, admin=make_admin(), reason="Reported.")

    quest.refresh_from_db()
    assert caught.value.code == "QUEST_NOT_DELETABLE"
    assert quest.is_deleted is False


@pytest.mark.django_db
def test_deleting_a_quest_requires_an_admin() -> None:
    """Deletion is an Admin action, not a settleable quest outcome."""
    quest = funded_quest()

    with pytest.raises(ApiError) as caught:
        delete_quest(quest_id=quest.id, admin=verified("not-admin@example.com"), reason="Reported.")

    assert caught.value.code == "FORBIDDEN_ROLE"


@pytest.mark.django_db
def test_deleting_an_already_deleted_quest_is_an_idempotent_replay() -> None:
    """A repeated deletion keeps the first result and moves no second refund."""
    quest = funded_quest()
    giver = quest.quest_giver
    admin = make_admin()
    delete_quest(quest_id=quest.id, admin=admin, reason="Reported.")

    repeated = delete_quest(quest_id=quest.id, admin=admin, reason="Reported again.")

    assert repeated.is_deleted
    assert repeated.deletion_reason == "Reported."
    assert refund_journals(quest) == 1
    assert account_balance(user_available_account(giver)) == PAYMENT
    assert_money_is_conserved()


# --- whole-lifecycle and transaction boundaries -------------------------------


@pytest.mark.django_db
def test_a_full_lifecycle_keeps_the_ledger_balanced() -> None:
    """Publish, apply, approve, start, complete, and confirm conserve every rupiah."""
    giver = verified("giver@example.com")
    adventurer = verified("adventurer@example.com")
    fund(giver, 100_000, key="top-up:lifecycle")

    quest = publish(giver)
    apply_to_quest(quest_id=quest.id, adventurer=adventurer)
    application = quest.applications.get(adventurer=adventurer)
    approve_application(quest_id=quest.id, giver=giver, application_id=application.id)
    start_work(quest_id=quest.id, adventurer=adventurer)
    complete_quest(quest_id=quest.id, adventurer=adventurer)
    confirm_quest(quest_id=quest.id, giver=giver)

    quest.refresh_from_db()
    assert quest.status == QuestStatus.PAID
    assert account_balance(user_available_account(adventurer)) == NET
    assert account_balance(commission_account()) == COMMISSION
    assert account_balance(user_available_account(giver)) == PAYMENT
    assert_money_is_conserved()


@pytest.mark.django_db(transaction=True)
def test_transitions_run_without_a_wrapping_transaction() -> None:
    """`select_for_update` needs a real transaction, and pytest's wrapper hides that.

    With the wrapper in place a lock taken outside an `atomic` block would pass
    here and raise `TransactionManagementError` in production, so the two money
    paths are exercised once without it.
    """
    quest, _application = assigned_quest(QuestStatus.COMPLETED)
    other = funded_quest()

    paid = confirm_quest(quest_id=quest.id, giver=quest.quest_giver)
    cancelled = cancel_quest(quest_id=other.id, giver=other.quest_giver)

    assert paid.status == QuestStatus.PAID
    assert cancelled.status == QuestStatus.CANCELLED
    assert_money_is_conserved()
