"""Wallet summary derivation tests for available balance, held balance, and range.

`available_balance` is derived from the caller's available ledger account and
`held_balance` is derived from their quest escrow accounts; the sequence range
describes the exact ledger entries from which those figures were computed.
"""

from __future__ import annotations

import uuid

import pytest

from apps.wallet.ledger import (
    Direction,
    EventType,
    commission_account,
    escrow_account,
    external_gateway_account,
    post_journal,
    user_available_account,
)
from apps.wallet.services import wallet_summary
from tests.factories import make_user

# --- wallet summary ----------------------------------------------------------


@pytest.mark.django_db
def test_the_wallet_summary_derives_both_figures_from_the_ledger() -> None:
    """Verify `wallet_summary` computes balances and sequence bounds from entries."""
    giver = make_user(email="giver@example.com")
    quest_id = uuid.uuid4()
    escrow = escrow_account(quest_id, giver=giver)

    post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key="top_up:summary",
        entries=[
            (external_gateway_account(), Direction.DEBIT, 100_000),
            (user_available_account(giver), Direction.CREDIT, 100_000),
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

    summary = wallet_summary(giver)

    assert summary.available_balance == 50_000
    assert summary.held_balance == 50_000
    # Three of the four lines touch the giver: the top-up credit, the hold debit,
    # and the escrow credit. The gateway line belongs to the gateway account.
    assert summary.ledger_range.entry_count == 3
    assert summary.ledger_range.from_seq is not None
    assert summary.ledger_range.to_seq is not None
    assert summary.ledger_range.to_seq >= summary.ledger_range.from_seq


@pytest.mark.django_db
def test_a_released_escrow_leaves_the_held_balance() -> None:
    """A released quest contributes zero, because its escrow account is emptied."""
    giver = make_user(email="giver@example.com")
    adventurer = make_user(email="adventurer@example.com")
    quest_id = uuid.uuid4()
    escrow = escrow_account(quest_id, giver=giver)

    post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key="top_up:released",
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
        event_type=EventType.ESCROW_RELEASE,
        idempotency_key=f"escrow_release:quest:{quest_id}",
        entries=[
            (escrow, Direction.DEBIT, 50_000),
            (user_available_account(adventurer), Direction.CREDIT, 45_000),
            (commission_account(), Direction.CREDIT, 5_000),
        ],
    )

    assert wallet_summary(giver).held_balance == 0
    assert wallet_summary(giver).available_balance == 0
    assert wallet_summary(adventurer).available_balance == 45_000
    # The Adventurer holds no escrow: they never funded a quest.
    assert wallet_summary(adventurer).held_balance == 0


@pytest.mark.django_db
def test_an_empty_wallet_reports_an_empty_range() -> None:
    """Verify an empty wallet reports zero balances and null sequence bounds."""
    summary = wallet_summary(make_user())

    assert summary.available_balance == 0
    assert summary.held_balance == 0
    assert summary.ledger_range.from_seq is None
    assert summary.ledger_range.to_seq is None
    assert summary.ledger_range.entry_count == 0
