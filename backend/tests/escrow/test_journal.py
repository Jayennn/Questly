"""Double-entry journal mechanics: posting, balancing, and idempotency.

Every test here verifies one of the core double-entry ledger invariants at the
service and database layers: every journal must have equal total debits and
credits, every entry amount must be strictly positive, and a duplicate
idempotency key cannot post a second transaction.
"""

from __future__ import annotations

import uuid

import pytest
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum

from apps.wallet.ledger import (
    AccountType,
    Direction,
    DuplicateJournal,
    EventType,
    ReferenceType,
    UnbalancedJournal,
    account_balance,
    commission_account,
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
from tests.escrow.ledger_assertions import total_credits, total_debits
from tests.factories import make_user

# --- journal mechanics -------------------------------------------------------


@pytest.mark.django_db
def test_a_balanced_journal_posts_its_lines() -> None:
    """A top-up is one transaction: a gateway debit and an available credit."""
    user = make_user()
    available = user_available_account(user)
    gateway = external_gateway_account()

    journal = post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key=f"top_up:{uuid.uuid4()}",
        entries=[
            (gateway, Direction.DEBIT, 100_000),
            (available, Direction.CREDIT, 100_000),
        ],
    )

    assert journal.event_type == "top_up"
    assert journal.entries.count() == 2
    assert account_balance(available) == 100_000


@pytest.mark.django_db
def test_an_unbalanced_journal_is_refused() -> None:
    """Verify `post_journal` refuses a journal whose debits differ from credits."""
    user = make_user()

    with pytest.raises(UnbalancedJournal):
        post_journal(
            event_type=EventType.TOP_UP,
            idempotency_key=f"top_up:{uuid.uuid4()}",
            entries=[
                (external_gateway_account(), Direction.DEBIT, 100_000),
                (user_available_account(user), Direction.CREDIT, 99_999),
            ],
        )

    assert LedgerTransaction.objects.count() == 0
    assert LedgerEntry.objects.count() == 0


@pytest.mark.django_db
def test_a_single_line_journal_is_refused() -> None:
    """One line can never balance, so it is rejected before the sum is compared."""
    user = make_user()

    with pytest.raises(UnbalancedJournal):
        post_journal(
            event_type=EventType.TOP_UP,
            idempotency_key=f"top_up:{uuid.uuid4()}",
            entries=[(user_available_account(user), Direction.CREDIT, 1)],
        )


@pytest.mark.django_db
def test_a_journal_needs_a_positive_amount() -> None:
    """A zero or negative line would balance while moving nothing, or invert."""
    user = make_user()
    gateway = external_gateway_account()

    for amount in (0, -1):
        with pytest.raises(UnbalancedJournal):
            post_journal(
                event_type=EventType.TOP_UP,
                idempotency_key=f"top_up:{amount}:{uuid.uuid4()}",
                entries=[
                    (gateway, Direction.DEBIT, amount),
                    (user_available_account(user), Direction.CREDIT, amount),
                ],
            )


@pytest.mark.django_db
def test_a_repeated_idempotency_key_cannot_post_twice() -> None:
    """Verify reusing an idempotency key raises `DuplicateJournal`."""
    user = make_user()
    key = f"top_up:{uuid.uuid4()}"
    entries = [
        (external_gateway_account(), Direction.DEBIT, 100_000),
        (user_available_account(user), Direction.CREDIT, 100_000),
    ]

    post_journal(event_type=EventType.TOP_UP, idempotency_key=key, entries=entries)

    with pytest.raises(DuplicateJournal):
        post_journal(event_type=EventType.TOP_UP, idempotency_key=key, entries=entries)

    assert LedgerTransaction.objects.count() == 1
    assert account_balance(user_available_account(user)) == 100_000


@pytest.mark.django_db
def test_journal_identity_is_unique_at_the_database_level() -> None:
    """The service guard is a courtesy; the unique index is the guarantee."""
    user = make_user()
    key = f"top_up:{uuid.uuid4()}"
    post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key=key,
        entries=[
            (external_gateway_account(), Direction.DEBIT, 1),
            (user_available_account(user), Direction.CREDIT, 1),
        ],
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        LedgerTransaction.objects.create(event_type="top_up", idempotency_key=key)


@pytest.mark.django_db
def test_every_journal_in_the_flow_is_zero_sum() -> None:
    """The conservation identity, checked across the whole quest lifecycle."""
    giver = make_user(email="giver@example.com")
    adventurer = make_user(email="adventurer@example.com")
    quest_id = uuid.uuid4()
    escrow = escrow_account(quest_id, giver=giver)

    post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key="top_up:1",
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
        reference=(ReferenceType.QUEST, quest_id),
    )
    post_journal(
        event_type=EventType.ESCROW_RELEASE,
        idempotency_key=f"escrow_release:quest:{quest_id}",
        entries=[
            (escrow, Direction.DEBIT, 50_000),
            (user_available_account(adventurer), Direction.CREDIT, 45_000),
            (commission_account(), Direction.CREDIT, 5_000),
        ],
        reference=(ReferenceType.QUEST, quest_id),
    )

    for journal in LedgerTransaction.objects.all():
        totals = journal.entries.aggregate(
            debit=Sum("amount", filter=Q(direction=Direction.DEBIT)),
            credit=Sum("amount", filter=Q(direction=Direction.CREDIT)),
        )
        assert totals["debit"] == totals["credit"], journal.event_type

    # No value was created or destroyed anywhere in the flow.
    assert total_credits() == total_debits()
    assert account_balance(user_available_account(giver)) == 50_000
    assert account_balance(user_available_account(adventurer)) == 45_000
    assert account_balance(commission_account()) == 5_000
    assert account_balance(escrow) == 0


# --- odd amounts through every remaining posting -----------------------------


@pytest.mark.django_db
def test_an_odd_amount_survives_refund_reserve_settle_and_reversal() -> None:
    """Round and odd amounts balance identically across every posting type.

    The odd case is where a rounding rule would hide, so each posting is
    exercised with an amount that does not divide by the commission rate.
    """
    giver = make_user(email="giver@example.com")
    odd = 100_003
    quest_id = uuid.uuid4()
    escrow = escrow_account(quest_id, giver=giver)
    available = user_available_account(giver)
    clearing = withdrawal_clearing_account()

    post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key="top_up:odd-all",
        entries=[
            (external_gateway_account(), Direction.DEBIT, odd),
            (available, Direction.CREDIT, odd),
        ],
    )
    post_journal(
        event_type=EventType.ESCROW_HOLD,
        idempotency_key=f"escrow_hold:quest:{quest_id}",
        entries=[(available, Direction.DEBIT, odd), (escrow, Direction.CREDIT, odd)],
    )
    post_journal(
        event_type=EventType.ESCROW_REFUND,
        idempotency_key=f"escrow_refund:quest:{quest_id}",
        entries=[(escrow, Direction.DEBIT, odd), (available, Direction.CREDIT, odd)],
    )

    assert account_balance(available) == odd
    assert account_balance(escrow) == 0

    post_journal(
        event_type=EventType.WITHDRAWAL_RESERVE,
        idempotency_key="withdrawal_reserve:odd",
        entries=[(available, Direction.DEBIT, odd), (clearing, Direction.CREDIT, odd)],
    )
    post_journal(
        event_type=EventType.WITHDRAWAL_REVERSAL,
        idempotency_key="withdrawal_reversal:odd",
        entries=[(clearing, Direction.DEBIT, odd), (available, Direction.CREDIT, odd)],
    )

    assert account_balance(available) == odd
    assert account_balance(clearing) == 0

    post_journal(
        event_type=EventType.WITHDRAWAL_RESERVE,
        idempotency_key="withdrawal_reserve:odd2",
        entries=[(available, Direction.DEBIT, odd), (clearing, Direction.CREDIT, odd)],
    )
    post_journal(
        event_type=EventType.WITHDRAWAL_SETTLE,
        idempotency_key="withdrawal_settle:odd",
        entries=[
            (clearing, Direction.DEBIT, odd),
            (external_gateway_account(), Direction.CREDIT, odd),
        ],
    )

    assert account_balance(clearing) == 0
    assert account_balance(external_gateway_account()) == 0
    assert total_credits() == total_debits()


@pytest.mark.django_db
def test_an_account_code_must_name_its_own_owner() -> None:
    """`USER_AVAILABLE:<A>` on a row that pays B would misdirect every derived figure.

    The prefix constraint only proves the code and the type agree; this proves the
    suffix names the row's own owner, so a statement cannot read one party's code
    on another party's money.
    """
    first = make_user(email="first@example.com")
    second = make_user(email="second@example.com")

    with pytest.raises(IntegrityError), transaction.atomic():
        LedgerAccount.objects.create(
            code=f"USER_AVAILABLE:{first.id}",
            account_type=AccountType.USER_AVAILABLE,
            user=second,
        )


@pytest.mark.django_db
def test_an_escrow_code_must_name_its_own_quest() -> None:
    """The same rule for the quest suffix."""
    giver = make_user()
    named = uuid.uuid4()

    with pytest.raises(IntegrityError), transaction.atomic():
        LedgerAccount.objects.create(
            code=f"USER_ESCROW:{named}",
            account_type=AccountType.USER_ESCROW,
            quest_id=uuid.uuid4(),
            user=giver,
        )


@pytest.mark.django_db
def test_a_journal_reference_type_must_come_from_the_closed_vocabulary() -> None:
    """Verify the database rejects a `reference_type` outside the vocabulary."""
    with pytest.raises(IntegrityError), transaction.atomic():
        LedgerTransaction.objects.create(
            event_type=EventType.TOP_UP,
            idempotency_key="top_up:badref",
            reference_type="qust",
            reference_id=uuid.uuid4(),
        )


@pytest.mark.django_db
def test_a_journal_reference_is_named_in_full_or_not_at_all() -> None:
    """A type with no id names nothing; an id with no type cannot be filtered."""
    with pytest.raises(IntegrityError), transaction.atomic():
        LedgerTransaction.objects.create(
            event_type=EventType.TOP_UP,
            idempotency_key="top_up:halftype",
            reference_type=ReferenceType.QUEST,
            reference_id=None,
        )

    with pytest.raises(IntegrityError), transaction.atomic():
        LedgerTransaction.objects.create(
            event_type=EventType.TOP_UP,
            idempotency_key="top_up:halfid",
            reference_type="",
            reference_id=uuid.uuid4(),
        )


@pytest.mark.django_db
def test_a_duplicate_key_is_not_mistaken_for_a_sequence_collision() -> None:
    """`_is_duplicate_journal` matches the idempotency index, not any 23505.

    Without this the guard could be replaced by `return True` and every test would
    still pass, while a `seq` collision was misreported as a replayed journal.
    """
    from django.db import IntegrityError as DjangoIntegrityError

    from apps.wallet.ledger import _is_duplicate_journal

    giver = make_user()
    existing = escrow_account(uuid.uuid4(), giver=giver)

    # A unique violation on a *different* index must not be read as a replay.
    with pytest.raises(DjangoIntegrityError) as caught:
        with transaction.atomic():
            LedgerAccount.objects.create(
                code=existing.code,
                account_type=AccountType.USER_ESCROW,
                quest_id=uuid.uuid4(),
                user=giver,
            )

    assert _is_duplicate_journal(caught.value) is False


@pytest.mark.django_db
def test_the_journal_records_the_reference_it_was_given() -> None:
    """Verify `post_journal` persists both `reference_type` and `reference_id`.

    Quest-filtered ledger queries read these two columns, so this test exercises
    `post_journal` directly rather than constructing `LedgerTransaction` rows by
    hand.
    """
    giver = make_user()
    quest_id = uuid.uuid4()

    journal = post_journal(
        event_type=EventType.ESCROW_HOLD,
        idempotency_key=journal_key(EventType.ESCROW_HOLD, "quest", quest_id),
        entries=[
            (user_available_account(giver), Direction.DEBIT, 1_000),
            (escrow_account(quest_id, giver=giver), Direction.CREDIT, 1_000),
        ],
        reference=(ReferenceType.QUEST, quest_id),
    )

    journal.refresh_from_db()
    assert journal.reference_type == "quest"
    assert journal.reference_id == quest_id


@pytest.mark.django_db
def test_a_journal_without_a_reference_records_none() -> None:
    """Omitting the pair is legal; it stores the empty type and a null id."""
    giver = make_user()

    journal = post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key="top_up:noref",
        entries=[
            (external_gateway_account(), Direction.DEBIT, 1_000),
            (user_available_account(giver), Direction.CREDIT, 1_000),
        ],
    )

    assert journal.reference_type == ""
    assert journal.reference_id is None
