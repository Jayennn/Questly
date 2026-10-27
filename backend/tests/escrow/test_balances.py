"""Derived account balances and platform commission split tests.

Account balances are never stored in a database column; every figure is derived
by summing credits minus debits across ledger entries. The commission split
tests verify half-up rounding and exact conservation across round and odd
payment amounts.
"""

from __future__ import annotations

import uuid

import pytest

from apps.wallet.ledger import (
    Direction,
    EventType,
    account_balance,
    commission_account,
    commission_split,
    escrow_account,
    external_gateway_account,
    post_journal,
    user_available_account,
    withdrawal_clearing_account,
)
from apps.wallet.models import (
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
    Wallet,
)
from tests.escrow.ledger_assertions import total_credits, total_debits
from tests.factories import make_user

# --- derived balances --------------------------------------------------------


@pytest.mark.django_db
def test_a_balance_is_derived_from_entries_and_never_stored() -> None:
    """Verify balances are computed from entries and no balance column exists."""
    user = make_user()
    available = user_available_account(user)

    post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key="top_up:a",
        entries=[
            (external_gateway_account(), Direction.DEBIT, 60_000),
            (available, Direction.CREDIT, 60_000),
        ],
    )
    post_journal(
        event_type=EventType.ESCROW_HOLD,
        idempotency_key="escrow_hold:a",
        entries=[
            (available, Direction.DEBIT, 50_000),
            (escrow_account(uuid.uuid4(), giver=user), Direction.CREDIT, 50_000),
        ],
    )

    assert account_balance(available) == 10_000
    # The invariant is structural: no wallet or ledger table has a balance
    # column, so there is nothing that could disagree with the entries.
    balance_columns = {"balance", "available_balance", "held_balance", "total_balance"}
    for model in (Wallet, LedgerAccount, LedgerTransaction, LedgerEntry):
        declared = {field.name for field in model._meta.get_fields()}
        assert not (declared & balance_columns), model.__name__


@pytest.mark.django_db
def test_an_account_with_no_entries_balances_to_zero() -> None:
    """An account exists before it is used, so the empty case is the common one."""
    assert account_balance(user_available_account(make_user())) == 0


@pytest.mark.django_db
def test_an_odd_amount_splits_without_losing_a_rupiah() -> None:
    """Verify an odd payment splits cleanly between Adventurer and commission.

    Commission is rounded half-up and the Adventurer receives the remainder, so
    the two credits always sum to the released escrow amount without losing or
    creating a rupiah.
    """
    giver = make_user(email="giver@example.com")
    adventurer = make_user(email="adventurer@example.com")
    quest_id = uuid.uuid4()
    escrow = escrow_account(quest_id, giver=giver)

    post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key="top_up:odd",
        entries=[
            (external_gateway_account(), Direction.DEBIT, 100_003),
            (user_available_account(giver), Direction.CREDIT, 100_003),
        ],
    )
    post_journal(
        event_type=EventType.ESCROW_HOLD,
        idempotency_key=f"escrow_hold:quest:{quest_id}",
        entries=[
            (user_available_account(giver), Direction.DEBIT, 100_003),
            (escrow, Direction.CREDIT, 100_003),
        ],
    )
    post_journal(
        event_type=EventType.ESCROW_RELEASE,
        idempotency_key=f"escrow_release:quest:{quest_id}",
        entries=[
            (escrow, Direction.DEBIT, 100_003),
            (user_available_account(adventurer), Direction.CREDIT, 90_003),
            (commission_account(), Direction.CREDIT, 10_000),
        ],
    )

    commission = account_balance(commission_account())
    net = account_balance(user_available_account(adventurer))
    assert commission + net == 100_003
    assert total_credits() == total_debits()


@pytest.mark.django_db
def test_a_refund_returns_the_full_amount_with_no_commission() -> None:
    """Verify an escrow refund returns 100% of held funds with zero commission."""
    giver = make_user()
    quest_id = uuid.uuid4()
    escrow = escrow_account(quest_id, giver=giver)

    post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key="top_up:refund",
        entries=[
            (external_gateway_account(), Direction.DEBIT, 50_000),
            (user_available_account(giver), Direction.CREDIT, 50_000),
        ],
    )
    post_journal(
        event_type=EventType.ESCROW_HOLD,
        idempotency_key=f"escrow_hold:quest:{quest_id}",
        entries=[
            (user_available_account(giver), Direction.DEBIT, 50_000),
            (escrow, Direction.CREDIT, 50_000),
        ],
    )
    post_journal(
        event_type=EventType.ESCROW_REFUND,
        idempotency_key=f"escrow_refund:quest:{quest_id}",
        entries=[
            (escrow, Direction.DEBIT, 50_000),
            (user_available_account(giver), Direction.CREDIT, 50_000),
        ],
    )

    assert account_balance(user_available_account(giver)) == 50_000
    assert account_balance(commission_account()) == 0
    assert account_balance(escrow) == 0


@pytest.mark.django_db
def test_the_withdrawal_flow_moves_money_to_the_gateway_boundary() -> None:
    """Reserve, settle, and reversal, each balanced, leaving clearing at zero."""
    adventurer = make_user()
    available = user_available_account(adventurer)
    clearing = withdrawal_clearing_account()

    post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key="top_up:wd",
        entries=[
            (external_gateway_account(), Direction.DEBIT, 45_000),
            (available, Direction.CREDIT, 45_000),
        ],
    )
    post_journal(
        event_type=EventType.WITHDRAWAL_RESERVE,
        idempotency_key="withdrawal_reserve:1",
        entries=[
            (available, Direction.DEBIT, 45_000),
            (clearing, Direction.CREDIT, 45_000),
        ],
    )

    # Reserved funds are not spendable but are still inside the platform.
    assert account_balance(available) == 0
    assert account_balance(clearing) == 45_000

    post_journal(
        event_type=EventType.WITHDRAWAL_SETTLE,
        idempotency_key="withdrawal_settle:1",
        entries=[
            (clearing, Direction.DEBIT, 45_000),
            (external_gateway_account(), Direction.CREDIT, 45_000),
        ],
    )

    assert account_balance(clearing) == 0
    assert account_balance(external_gateway_account()) == 0
    assert total_credits() == total_debits()


@pytest.mark.django_db
def test_a_rejected_withdrawal_returns_the_funds() -> None:
    """Verify a withdrawal reversal returns reserved funds from clearing."""
    adventurer = make_user()
    available = user_available_account(adventurer)
    clearing = withdrawal_clearing_account()

    post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key="top_up:wd2",
        entries=[
            (external_gateway_account(), Direction.DEBIT, 20_000),
            (available, Direction.CREDIT, 20_000),
        ],
    )
    post_journal(
        event_type=EventType.WITHDRAWAL_RESERVE,
        idempotency_key="withdrawal_reserve:2",
        entries=[
            (available, Direction.DEBIT, 20_000),
            (clearing, Direction.CREDIT, 20_000),
        ],
    )
    post_journal(
        event_type=EventType.WITHDRAWAL_REVERSAL,
        idempotency_key="withdrawal_reversal:2",
        entries=[
            (clearing, Direction.DEBIT, 20_000),
            (available, Direction.CREDIT, 20_000),
        ],
    )

    assert account_balance(available) == 20_000
    assert account_balance(clearing) == 0


# --- commission split --------------------------------------------------------


@pytest.mark.django_db
def test_the_commission_split_rounds_half_up_as_the_contract_specifies() -> None:
    """Verify platform commission uses half-up rounding rather than floor.

    Flooring diverges whenever the product of payment and rate ends in `.5` —
    for example, 10% of 10,005 is 1,000.5, which rounds half-up to 1,001 while
    leaving 9,004 for the Adventurer.
    """
    # Exactly .5 rounds up.
    assert commission_split(10_005) == (9_004, 1_001)
    # Below .5 rounds down.
    assert commission_split(10_004) == (9_004, 1_000)
    # Non-round amount where fractional remainder is below .5.
    assert commission_split(33_333) == (30_000, 3_333)
    # Standard round amount split at 10% commission.
    assert commission_split(50_000) == (45_000, 5_000)


@pytest.mark.django_db
def test_the_commission_split_conserves_the_payment_on_round_amounts() -> None:
    """Rp50.000 releases as Rp45.000 to the Adventurer and Rp5.000 to the platform."""
    assert commission_split(50_000) == (45_000, 5_000)


@pytest.mark.django_db
def test_the_commission_split_conserves_every_odd_amount() -> None:
    """The release test hardcodes its literals, so the split itself is asserted here.

    Half-up rounding means the Adventurer absorbs the remainder; the important
    property is that the two parts always sum to the payment, so no fraction is
    created or destroyed.
    """
    for amount in (1, 3, 7, 99, 100_003, 999_999):
        net, commission = commission_split(amount)
        assert net + commission == amount, amount
        assert commission >= 0
        assert net >= 0


@pytest.mark.django_db
def test_the_commission_split_honours_the_rate_bounds() -> None:
    """0 and 100 are legal; anything outside would return a negative part."""
    assert commission_split(1_000, rate_percent=0) == (1_000, 0)
    assert commission_split(1_000, rate_percent=100) == (0, 1_000)

    for rate in (-1, 101, 150):
        with pytest.raises(ValueError, match="between 0 and 100"):
            commission_split(1_000, rate_percent=rate)


@pytest.mark.django_db
def test_a_negative_payment_is_refused() -> None:
    """Verify that `commission_split` rejects negative payment amounts."""
    with pytest.raises(ValueError, match="cannot be negative"):
        commission_split(-1)
