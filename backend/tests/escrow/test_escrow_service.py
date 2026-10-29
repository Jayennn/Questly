"""Escrow hold, release, and refund service tests.

These tests verify the domain invariants of the escrow lifecycle: a hold moves
funds from the giver's available balance into a quest-specific escrow account,
a release splits held funds between the Adventurer and platform commission
without losing a rupiah, a refund returns the full held amount with zero
commission, and a resolved hold cannot be released or refunded a second time.
"""

from __future__ import annotations

import uuid

import pytest
from django.db import IntegrityError, transaction

from apps.accounts.exceptions import ApiError
from apps.escrow.models import EscrowHold, EscrowStatus
from apps.escrow.services import hold, refund, release
from apps.wallet.ledger import (
    account_balance,
    commission_account,
    escrow_account,
    user_available_account,
)
from apps.wallet.services import wallet_summary
from tests.escrow.ledger_assertions import assert_money_is_conserved
from tests.factories import fund, make_quest, make_user

# --- hold --------------------------------------------------------------------


@pytest.mark.django_db
def test_a_hold_moves_the_payment_from_available_to_escrow() -> None:
    """Verify placing a hold moves funds from available to escrow in one journal."""
    giver = make_user()
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_000)

    record = hold(giver=giver, quest_id=quest_id, amount=50_000)

    assert record.status == EscrowStatus.HELD
    assert record.amount == 50_000
    assert record.released_at is None
    assert record.quest_id == quest_id
    assert account_balance(user_available_account(giver)) == 50_000
    assert account_balance(escrow_account(quest_id, giver=giver)) == 50_000
    assert wallet_summary(giver).held_balance == 50_000
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_hold_beyond_the_available_balance_is_refused() -> None:
    """Publishing without funds is `402`, not a negative balance."""
    giver = make_user()
    fund(giver, 10_000)

    with pytest.raises(ApiError) as caught:
        hold(giver=giver, quest_id=make_quest(giver=giver).id, amount=50_000)

    assert caught.value.code == "INSUFFICIENT_BALANCE"
    assert caught.value.status_code == 402
    assert EscrowHold.objects.count() == 0


@pytest.mark.django_db
def test_a_hold_of_zero_is_refused() -> None:
    """Verify placing a zero-amount escrow hold raises a validation error."""
    giver = make_user()
    fund(giver, 10_000)

    with pytest.raises(ApiError) as caught:
        hold(giver=giver, quest_id=make_quest(giver=giver).id, amount=0)

    assert caught.value.code == "VALIDATION_ERROR"


@pytest.mark.django_db
def test_a_quest_can_hold_only_once() -> None:
    """Verify the database unique constraint prevents multiple holds per quest."""
    giver = make_user()
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_000)
    hold(giver=giver, quest_id=quest_id, amount=50_000)

    with pytest.raises(IntegrityError), transaction.atomic():
        EscrowHold.objects.create(
            quest_id=quest_id,
            giver=giver,
            ledger_account=escrow_account(quest_id, giver=giver),
            amount=50_000,
        )


# --- release -----------------------------------------------------------------


@pytest.mark.django_db
def test_a_release_splits_the_payment_ninety_ten() -> None:
    """Verify releasing escrow credits 90% to the Adventurer and 10% to commission."""
    giver = make_user(email="giver@example.com")
    adventurer = make_user(email="adventurer@example.com")
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_000)
    hold(giver=giver, quest_id=quest_id, amount=50_000)

    result = release(quest_id=quest_id, adventurer=adventurer)

    assert result.net == 45_000
    assert result.commission == 5_000
    assert account_balance(user_available_account(adventurer)) == 45_000
    assert account_balance(commission_account()) == 5_000
    assert account_balance(escrow_account(quest_id, giver=giver)) == 0
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_release_resolves_the_hold() -> None:
    """Verify releasing escrow marks the hold released and clears held balance."""
    giver = make_user(email="giver@example.com")
    adventurer = make_user(email="adventurer@example.com")
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_000)
    hold(giver=giver, quest_id=quest_id, amount=50_000)

    release(quest_id=quest_id, adventurer=adventurer)

    record = EscrowHold.objects.get(quest_id=quest_id)
    assert record.status == EscrowStatus.RELEASED
    assert record.released_at is not None
    assert wallet_summary(giver).held_balance == 0


@pytest.mark.django_db
def test_an_odd_payment_splits_without_losing_a_rupiah() -> None:
    """Verify releasing an odd escrow amount rounds half-up and conserves total."""
    giver = make_user(email="giver@example.com")
    adventurer = make_user(email="adventurer@example.com")
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_003)
    hold(giver=giver, quest_id=quest_id, amount=100_003)

    result = release(quest_id=quest_id, adventurer=adventurer)

    assert result.net + result.commission == 100_003
    assert result.commission == 10_000
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_release_twice_is_refused() -> None:
    """A second confirmation must not pay the Adventurer twice."""
    giver = make_user(email="giver@example.com")
    adventurer = make_user(email="adventurer@example.com")
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_000)
    hold(giver=giver, quest_id=quest_id, amount=50_000)
    release(quest_id=quest_id, adventurer=adventurer)

    with pytest.raises(ApiError) as caught:
        release(quest_id=quest_id, adventurer=adventurer)

    assert caught.value.code == "ESCROW_ALREADY_RELEASED"
    assert caught.value.status_code == 409
    assert account_balance(user_available_account(adventurer)) == 45_000


@pytest.mark.django_db
def test_a_refund_after_a_release_is_refused() -> None:
    """The reverse order is refused for the same reason."""
    giver = make_user(email="giver@example.com")
    adventurer = make_user(email="adventurer@example.com")
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_000)
    hold(giver=giver, quest_id=quest_id, amount=50_000)
    release(quest_id=quest_id, adventurer=adventurer)

    with pytest.raises(ApiError) as caught:
        refund(quest_id=quest_id)

    assert caught.value.code == "ESCROW_ALREADY_RELEASED"


# --- refund ------------------------------------------------------------------


@pytest.mark.django_db
def test_a_refund_returns_the_full_payment_with_no_commission() -> None:
    """Verify refunding escrow returns the full amount with zero commission."""
    giver = make_user()
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_000)
    hold(giver=giver, quest_id=quest_id, amount=50_000)

    refund(quest_id=quest_id)

    assert account_balance(user_available_account(giver)) == 100_000
    assert account_balance(commission_account()) == 0
    assert account_balance(escrow_account(quest_id, giver=giver)) == 0
    assert EscrowHold.objects.get(quest_id=quest_id).status == EscrowStatus.REFUNDED
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_refund_twice_is_refused() -> None:
    """Verify that an already refunded hold cannot be refunded a second time."""
    giver = make_user()
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_000)
    hold(giver=giver, quest_id=quest_id, amount=50_000)
    refund(quest_id=quest_id)

    with pytest.raises(ApiError) as caught:
        refund(quest_id=quest_id)

    assert caught.value.code == "ESCROW_ALREADY_RELEASED"
    assert account_balance(user_available_account(giver)) == 100_000


@pytest.mark.django_db
def test_a_refund_of_an_unknown_quest_is_not_found() -> None:
    """Verify refunding a quest with no escrow hold raises resource-not-found."""
    with pytest.raises(ApiError) as caught:
        refund(quest_id=uuid.uuid4())

    assert caught.value.code == "RESOURCE_NOT_FOUND"


# --- audit metadata, transactions, and idempotency ---------------------------


@pytest.mark.django_db
def test_the_release_audit_metadata_matches_the_contract_keys() -> None:
    """Verify releasing escrow records the expected audit log metadata keys.

    The Admin audit log view reads these exact metadata keys, and a key rename
    would pass every balance assertion unless verified directly.
    """
    from apps.audit.models import AuditAction, AuditLog

    giver = make_user(email="giver@example.com")
    adventurer = make_user(email="adventurer@example.com")
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_000)
    hold(giver=giver, quest_id=quest_id, amount=50_000)

    release(quest_id=quest_id, adventurer=adventurer)

    entry = AuditLog.objects.get(action=AuditAction.ESCROW_RELEASED)
    assert set(entry.metadata) == {
        "payment_amount",
        "platform_commission",
        "adventurer_net",
        "ledger_transaction_id",
    }
    assert entry.metadata["payment_amount"] == 50_000
    assert entry.metadata["platform_commission"] == 5_000
    assert entry.metadata["adventurer_net"] == 45_000


@pytest.mark.django_db
def test_the_refund_audit_metadata_matches_the_contract_keys() -> None:
    """Verify refunding escrow records amount, transaction ID, and reason."""
    from apps.audit.models import AuditAction, AuditLog

    giver = make_user()
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_000)
    hold(giver=giver, quest_id=quest_id, amount=50_000)

    refund(quest_id=quest_id, reason="quest_cancelled")

    entry = AuditLog.objects.get(action=AuditAction.ESCROW_REFUNDED)
    assert set(entry.metadata) == {
        "payment_amount",
        "ledger_transaction_id",
        "reason",
    }
    assert entry.metadata["reason"] == "quest_cancelled"


@pytest.mark.django_db(transaction=True)
def test_a_release_and_a_refund_work_outside_a_wrapping_transaction() -> None:
    """`select_for_update` needs a real transaction, and pytest hides that.

    `@pytest.mark.django_db` wraps every test in one, so a lock taken before the
    `atomic()` block passes here and raises `TransactionManagementError` in
    production. `transaction=True` removes the wrapper, which is the only way this
    test can see the bug.
    """
    giver = make_user(email="giver@example.com")
    adventurer = make_user(email="adventurer@example.com")
    first_quest = make_quest(giver=giver).id
    second_quest = make_quest(giver=giver).id

    fund(giver, 100_000, key="top_up:txn")
    hold(giver=giver, quest_id=first_quest, amount=50_000)
    hold(giver=giver, quest_id=second_quest, amount=40_000)

    released = release(quest_id=first_quest, adventurer=adventurer)
    refunded = refund(quest_id=second_quest, reason="quest_cancelled")

    assert released.net == 45_000
    assert refunded.posted is True
    assert account_balance(user_available_account(adventurer)) == 45_000
    assert account_balance(user_available_account(giver)) == 50_000
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_refund_is_an_idempotent_no_op_when_already_refunded() -> None:
    """Verify `refund(..., idempotent=True)` on a refunded hold does not repost."""
    giver = make_user()
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_000)
    hold(giver=giver, quest_id=quest_id, amount=50_000)
    first = refund(quest_id=quest_id, reason="quest_cancelled")

    second = refund(quest_id=quest_id, reason="quest_cancelled", idempotent=True)

    assert first.posted is True
    assert second.posted is False
    assert second.journal_id is None
    assert second.status == EscrowStatus.REFUNDED
    assert account_balance(user_available_account(giver)) == 100_000
    assert_money_is_conserved()


@pytest.mark.django_db
def test_an_idempotent_refund_of_a_released_hold_does_not_post() -> None:
    """Verify `refund(..., idempotent=True)` on a released hold moves no money."""
    giver = make_user(email="giver@example.com")
    adventurer = make_user(email="adventurer@example.com")
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_000)
    hold(giver=giver, quest_id=quest_id, amount=50_000)
    release(quest_id=quest_id, adventurer=adventurer)

    result = refund(quest_id=quest_id, idempotent=True)

    assert result.posted is False
    assert result.status == EscrowStatus.RELEASED
    # The ledger is what proves nothing moved, not the boolean.
    assert account_balance(user_available_account(adventurer)) == 45_000
    assert account_balance(commission_account()) == 5_000
    assert account_balance(escrow_account(quest_id, giver=giver)) == 0
    assert_money_is_conserved()


@pytest.mark.django_db
def test_a_resolved_hold_must_carry_its_timestamp() -> None:
    """Verify the database rejects a resolved hold with a null `released_at`."""
    giver = make_user()
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_000)
    record = hold(giver=giver, quest_id=quest_id, amount=50_000)

    with pytest.raises(IntegrityError), transaction.atomic():
        EscrowHold.objects.filter(pk=record.pk).update(status=EscrowStatus.RELEASED)


@pytest.mark.django_db
def test_a_live_hold_must_not_carry_a_timestamp() -> None:
    """Verify the database rejects an active `held` row that sets `released_at`."""
    giver = make_user()
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_000)
    record = hold(giver=giver, quest_id=quest_id, amount=50_000)

    with pytest.raises(IntegrityError), transaction.atomic():
        EscrowHold.objects.filter(pk=record.pk).update(released_at="2026-01-01T00:00:00Z")


@pytest.mark.django_db
def test_the_hold_records_the_journal_it_posted() -> None:
    """The audit trail names the transaction, so an operator can find the money."""
    giver = make_user()
    quest_id = make_quest(giver=giver).id
    fund(giver, 100_000)

    hold(giver=giver, quest_id=quest_id, amount=50_000)

    from apps.audit.models import AuditAction, AuditLog

    entry = AuditLog.objects.get(action=AuditAction.ESCROW_HELD)
    assert entry.object_id == quest_id
    assert entry.metadata["payment_amount"] == 50_000
