"""Chart of accounts and ledger entry sequencing tests.

An account's code is its unique identity and encodes its owner or role, so
these tests verify that database constraints reject rows whose code, type, or
ownership columns disagree with one another, and that ledger entries receive
monotonically increasing sequence numbers.
"""

from __future__ import annotations

import uuid

import pytest
from django.db import IntegrityError, transaction

from apps.wallet.ledger import (
    AccountType,
    ConflictingAccount,
    Direction,
    EventType,
    ReferenceType,
    account_balance,
    commission_account,
    commission_split,
    escrow_account,
    external_gateway_account,
    journal_key,
    post_journal,
    user_available_account,
    withdrawal_clearing_account,
)
from apps.wallet.models import (
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
)
from apps.wallet.services import wallet_summary
from tests.factories import make_user

# --- accounts and sequence ---------------------------------------------------


@pytest.mark.django_db
def test_accounts_are_created_once_per_code() -> None:
    """`code` is the identity, so asking twice returns the same account."""
    user = make_user()

    assert user_available_account(user).pk == user_available_account(user).pk
    assert commission_account().pk == commission_account().pk
    assert withdrawal_clearing_account().pk == withdrawal_clearing_account().pk
    assert LedgerAccount.objects.filter(account_type=AccountType.PLATFORM_COMMISSION).count() == 1


@pytest.mark.django_db
def test_an_account_code_names_its_owner() -> None:
    """Verify each account helper formats its code with prefix and owner ID."""
    user = make_user()
    quest_id = uuid.uuid4()

    assert user_available_account(user).code == f"USER_AVAILABLE:{user.id}"
    assert escrow_account(quest_id, giver=user).code == f"USER_ESCROW:{quest_id}"
    assert commission_account().code == "PLATFORM_COMMISSION"
    assert withdrawal_clearing_account().code == "WITHDRAWAL_CLEARING"
    assert external_gateway_account().code == "EXTERNAL_GATEWAY"


@pytest.mark.django_db
def test_an_account_code_is_unique_in_the_database() -> None:
    """Verify that the database rejects a duplicate ledger account code."""
    user = make_user()
    user_available_account(user)

    with pytest.raises(IntegrityError), transaction.atomic():
        LedgerAccount.objects.create(
            code=f"USER_AVAILABLE:{user.id}",
            account_type=AccountType.USER_AVAILABLE,
            user=user,
        )


@pytest.mark.django_db
def test_entries_carry_a_monotonic_sequence() -> None:
    """Verify ledger entries receive strictly increasing sequence numbers."""
    user = make_user()
    available = user_available_account(user)

    for index in range(3):
        post_journal(
            event_type=EventType.TOP_UP,
            idempotency_key=f"top_up:seq:{index}",
            entries=[
                (external_gateway_account(), Direction.DEBIT, 1_000),
                (available, Direction.CREDIT, 1_000),
            ],
        )

    sequence = list(LedgerEntry.objects.order_by("seq").values_list("seq", flat=True))
    # Three journals of two lines each, so six entries with six distinct seqs.
    assert len(sequence) == 6
    assert len(set(sequence)) == 6
    assert sequence[0] >= 1

    # Real monotonicity: every line of a later journal has a higher `seq` than
    # every line of an earlier one, which is what makes cursor pagination over
    # the ledger skip nothing. Asserting `sequence == sorted(sequence)` on a
    # queryset already ordered by `seq` would pass with the ordering removed.
    bounds = [
        (
            journal.entries.order_by("seq").values_list("seq", flat=True).first(),
            journal.entries.order_by("seq").values_list("seq", flat=True).last(),
        )
        for journal in LedgerTransaction.objects.order_by("created_at", "id")
    ]
    for earlier, later in zip(bounds, bounds[1:], strict=False):
        assert earlier[1] is not None
        assert later[0] is not None
        assert earlier[1] < later[0]


@pytest.mark.django_db
def test_the_account_type_matches_the_code_prefix() -> None:
    """A `USER_ESCROW` code on a `platform_commission` row would mis-state ownership."""
    user = make_user()

    with pytest.raises(IntegrityError), transaction.atomic():
        LedgerAccount.objects.create(
            code=f"USER_AVAILABLE:{user.id}",
            account_type=AccountType.PLATFORM_COMMISSION,
        )


# --- account ownership -------------------------------------------------------


@pytest.mark.django_db
def test_an_escrow_account_cannot_be_created_without_a_giver() -> None:
    """Verify that an escrow account requires a giver user reference.

    The wallet summary attributes `held_balance` to the giver who funded the
    escrow, so an ownerless escrow row would hide held funds from their owner.
    """
    with pytest.raises(IntegrityError), transaction.atomic():
        LedgerAccount.objects.create(
            code=f"USER_ESCROW:{uuid.uuid4()}",
            account_type=AccountType.USER_ESCROW,
            quest_id=uuid.uuid4(),
        )


@pytest.mark.django_db
def test_an_escrow_account_can_be_resolved_twice_by_the_same_giver() -> None:
    """Verify resolving an escrow account twice for the same giver is idempotent.

    The escrow service creates the account on publish and resolves it again on
    release or refund in a later request with no in-memory handle. Raising on
    the second lookup would trap funds inside escrow permanently.
    """
    giver = make_user()
    quest_id = uuid.uuid4()

    first = escrow_account(quest_id, giver=giver)
    second = escrow_account(quest_id, giver=giver)

    assert first.pk == second.pk
    assert LedgerAccount.objects.filter(code=f"USER_ESCROW:{quest_id}").count() == 1


@pytest.mark.django_db
def test_a_user_available_account_can_be_resolved_twice() -> None:
    """Registration creates it; every later credit resolves it again."""
    user = make_user()

    first = user_available_account(user)
    second = user_available_account(user)

    assert first.pk == second.pk
    assert LedgerAccount.objects.filter(code=f"USER_AVAILABLE:{user.id}").count() == 1


@pytest.mark.django_db
def test_a_held_escrow_can_be_released_in_a_later_call() -> None:
    """The end-to-end shape of the bug: hold in one call, release in another."""
    giver = make_user(email="giver@example.com")
    adventurer = make_user(email="adventurer@example.com")
    quest_id = uuid.uuid4()

    post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key="top_up:resolve",
        entries=[
            (external_gateway_account(), Direction.DEBIT, 50_000),
            (user_available_account(giver), Direction.CREDIT, 50_000),
        ],
    )
    post_journal(
        event_type=EventType.ESCROW_HOLD,
        idempotency_key=journal_key(EventType.ESCROW_HOLD, "quest", quest_id),
        entries=[
            (user_available_account(giver), Direction.DEBIT, 50_000),
            (escrow_account(quest_id, giver=giver), Direction.CREDIT, 50_000),
        ],
    )

    # A later request re-resolves both accounts rather than reusing handles.
    net, commission = commission_split(50_000)
    post_journal(
        event_type=EventType.ESCROW_RELEASE,
        idempotency_key=journal_key(EventType.ESCROW_RELEASE, "quest", quest_id),
        entries=[
            (escrow_account(quest_id, giver=giver), Direction.DEBIT, 50_000),
            (user_available_account(adventurer), Direction.CREDIT, net),
            (commission_account(), Direction.CREDIT, commission),
        ],
        reference=(ReferenceType.QUEST, quest_id),
    )

    assert account_balance(escrow_account(quest_id, giver=giver)) == 0
    assert account_balance(user_available_account(adventurer)) == 45_000
    assert wallet_summary(giver).held_balance == 0


@pytest.mark.django_db
def test_an_escrow_account_cannot_be_re_owned_by_another_giver() -> None:
    """A second caller naming a different giver must fail rather than be ignored."""
    first = make_user(email="first@example.com")
    second = make_user(email="second@example.com")
    quest_id = uuid.uuid4()

    escrow_account(quest_id, giver=first)

    with pytest.raises(ConflictingAccount):
        escrow_account(quest_id, giver=second)


@pytest.mark.django_db
def test_a_held_escrow_is_counted_for_its_giver() -> None:
    """Verify held funds in a quest escrow account count toward the giver."""
    giver = make_user()
    quest_id = uuid.uuid4()
    escrow = escrow_account(quest_id, giver=giver)

    post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key="top_up:owned",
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

    assert account_balance(escrow) == 50_000
    assert wallet_summary(giver).held_balance == 50_000
