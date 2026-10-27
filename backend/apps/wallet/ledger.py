"""The journal: posting, accounts, and derived balances.

This module is the only place money moves, enforcing three core double-entry
ledger invariants in one place rather than at every call site:

1. A journal balances. `post_journal` refuses a set whose debits and credits
   differ, and it refuses it before writing anything, so a half-posted journal
   cannot exist even inside a transaction that is later rolled back.
2. A balance is derived. `account_balance` sums entries and is the only
   arithmetic that produces a figure a response may state. No model has a
   balance column to disagree with it.
3. A journal posts once. `idempotency_key` is unique in the database, and a
   second attempt raises `DuplicateJournal` instead of moving money twice.

Callers do not construct entries by hand. The escrow and withdrawal modules
compose their operations from `post_journal`, and each operation is one named
event with its own deterministic key.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from django.db import IntegrityError, connection, models, transaction
from django.db.models import BigIntegerField, Case, F, Sum, When

from apps.accounts.models import User
from apps.wallet.models import (
    AccountType,
    Direction,
    EventType,
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
    ReferenceType,
)

# The public surface. The enums are re-exported because every caller of this
# module needs them to name a direction and an event, and importing them from
# two modules would let a caller miss that they belong to the same vocabulary.
__all__ = [
    "AccountType",
    "ConflictingAccount",
    "DEFAULT_COMMISSION_RATE",
    "Direction",
    "DuplicateJournal",
    "ENTRY_SEQUENCE",
    "Entry",
    "EventType",
    "IDEMPOTENCY_KEY_CONSTRAINT",
    "LedgerError",
    "ReferenceType",
    "UnbalancedJournal",
    "account_balance",
    "commission_account",
    "commission_split",
    "constraint_name",
    "escrow_account",
    "external_gateway_account",
    "journal_key",
    "post_journal",
    "user_available_account",
    "withdrawal_clearing_account",
]

# Allocated by the database so the order is total across concurrent writers.
ENTRY_SEQUENCE = "wallet_ledger_entry_seq"


def _unique_index_name(model: type[models.Model], field_name: str) -> str:
    """Return the unique constraint name Django generates for a model field.

    Derived from the model metadata (`{db_table}_{column}_key`) rather than
    hardcoded, so renaming the field or table keeps duplicate-key translation
    accurate instead of silently degrading into an unhandled `IntegrityError`.
    """
    meta = model._meta
    field = meta.get_field(field_name)
    column = getattr(field, "column", field_name)
    return f"{meta.db_table}_{column}_key"


IDEMPOTENCY_KEY_CONSTRAINT = _unique_index_name(LedgerTransaction, "idempotency_key")

# The platform commission rate is 10 percent. Named as a constant rather than
# left as an inline literal so a caller cannot quietly use a different rate
# than the configured default.
DEFAULT_COMMISSION_RATE = 10


# One line of a journal: the account, which side, and how much. A typed alias
# rather than a bare tuple, so `direction` is `Direction` and not `str` — that is
# the field whose corruption silently inverts money. A NamedTuple would give the
# same typing but would introduce a second type to construct at every call site,
# and no consumer reads a field by name: every one destructures in a loop.
Entry = tuple[LedgerAccount, Direction, int]

# What a journal refers to: the type and the id, always together. A single
# optional pair rather than two loose parameters, so "a type with no id" and "an
# id with no type" cannot be passed at all.
Reference = tuple[ReferenceType, uuid.UUID]


def journal_key(event_type: str, *parts: object) -> str:
    """The idempotency key for one business event.

    `event_type` followed by the identifiers that make the event unique, joined
    with colons: `escrow_release:quest:<quest_id>`. One function rather than a
    literal at every call site, because the whole no-double-post guarantee rests
    on two callers of the same event producing the same string.
    """
    return ":".join([event_type, *(str(part) for part in parts)])


class LedgerError(Exception):
    """Base class for a refused posting, so callers can catch the family.

    Only refusals a caller can answer with a 4xx belong here. A programming
    error raises something outside this family so it cannot be swallowed.
    """


class UnbalancedJournal(LedgerError):
    """The journal's debits and credits do not agree, so it is not posted."""


class DuplicateJournal(LedgerError):
    """A journal with this idempotency key was already posted.

    Carries the original so a retry can return the same answer instead of
    inventing a second one.
    """

    def __init__(self, idempotency_key: str, journal: LedgerTransaction | None) -> None:
        """Store the colliding idempotency key and the previously posted journal."""
        super().__init__(f"Journal {idempotency_key!r} was already posted.")
        self.idempotency_key = idempotency_key
        self.journal = journal


class ConflictingAccount(Exception):
    """An account code was asked for with an owner that disagrees with the row.

    Deliberately not a `LedgerError`: that family means "the journal was
    refused", which a caller answers with a 4xx. This is a programming error —
    two code paths disagreeing about who owns an account — so it must reach the
    500 path rather than be swallowed by an `except LedgerError`.
    """


# --- accounts ----------------------------------------------------------------


def _account(
    code: str,
    account_type: str,
    *,
    user: User | None = None,
    quest_id: uuid.UUID | None = None,
) -> LedgerAccount:
    """Get or create one account by code.

    `code` is the identity, so a second call returns the same row rather than
    creating a second pot with the same name — which is what makes
    `escrow_account` safe to call again when a later request releases or refunds
    a quest it never saw created.

    The owner is compared on an existing row instead of being overwritten: an
    escrow attributed to the wrong giver would report that giver's
    `held_balance` wrongly rather than fail. The two owner columns are named
    explicitly rather than derived from the parameter names, because `quest_id`
    is already a column name and `f"{name}_id"` would look for `quest_id_id`.
    """
    account, created = LedgerAccount.objects.get_or_create(
        code=code,
        defaults={"account_type": account_type, "user": user, "quest_id": quest_id},
    )
    if not created and (
        account.user_id != (user.pk if user else None) or account.quest_id != quest_id
    ):
        raise ConflictingAccount(f"Account {code!r} already belongs to a different owner.")
    return account


def user_available_account(user: User) -> LedgerAccount:
    """`USER_AVAILABLE:<user_id>`: money the user may spend or withdraw."""
    return _account(
        f"USER_AVAILABLE:{user.id}",
        AccountType.USER_AVAILABLE,
        user=user,
    )


def escrow_account(quest_id: uuid.UUID, giver: User) -> LedgerAccount:
    """`USER_ESCROW:<quest_id>`: money held for one quest.

    `giver` is required, not optional. The wallet summary derives `held_balance`
    from the caller's escrow accounts, so an escrow account without an owner is
    money that belongs to somebody and is reported as nobody's — a silent zero
    rather than an error. The database constraint refuses that shape too.
    """
    return _account(
        f"USER_ESCROW:{quest_id}",
        AccountType.USER_ESCROW,
        quest_id=quest_id,
        user=giver,
    )


def commission_account() -> LedgerAccount:
    """`PLATFORM_COMMISSION`: accumulated platform revenue."""
    return _account("PLATFORM_COMMISSION", AccountType.PLATFORM_COMMISSION)


def withdrawal_clearing_account() -> LedgerAccount:
    """`WITHDRAWAL_CLEARING`: money in flight to a bank account."""
    return _account("WITHDRAWAL_CLEARING", AccountType.WITHDRAWAL_CLEARING)


def external_gateway_account() -> LedgerAccount:
    """`EXTERNAL_GATEWAY`: the boundary where money enters or leaves."""
    return _account("EXTERNAL_GATEWAY", AccountType.EXTERNAL_GATEWAY)


# --- posting -----------------------------------------------------------------


def post_journal(
    *,
    event_type: str,
    idempotency_key: str,
    entries: Sequence[Entry],
    reference: Reference | None = None,
) -> LedgerTransaction:
    """Post one balanced journal, or raise without writing anything.

    The validation runs before the transaction opens, so an unbalanced set never
    reaches the database. The write is atomic so a journal and its lines are
    never observable apart.

    The reference is one optional pair rather than two independent parameters,
    because a type without an id names nothing and an id without a type cannot be
    filtered — the illegal half-named state is not expressible here, and the
    database constraint covers writes that bypass this function.
    """
    _require_balanced(entries)
    reference_type, reference_id = reference or ("", None)

    try:
        with transaction.atomic():
            journal = LedgerTransaction.objects.create(
                event_type=event_type,
                idempotency_key=idempotency_key,
                reference_type=reference_type,
                reference_id=reference_id,
            )
            sequences = _allocate_sequences(len(entries))
            LedgerEntry.objects.bulk_create(
                [
                    LedgerEntry(
                        transaction=journal,
                        account=account,
                        direction=direction,
                        amount=amount,
                        seq=seq,
                    )
                    for (account, direction, amount), seq in zip(entries, sequences, strict=True)
                ]
            )
    except IntegrityError as exc:
        if _is_duplicate_journal(exc):
            raise DuplicateJournal(idempotency_key, _existing_journal(idempotency_key)) from exc
        raise

    return journal


def _require_balanced(entries: Sequence[Entry]) -> None:
    """Refuse a set that cannot be a journal.

    A single line can never balance, so it is called out separately rather than
    left to fail the sum comparison — the message says what is wrong instead of
    reporting a mismatch between one number and zero.
    """
    if len(entries) < 2:
        raise UnbalancedJournal("A journal needs at least two lines: one debit and one credit.")

    for _account_row, direction, amount in entries:
        if direction not in Direction.values:
            raise UnbalancedJournal(f"Unknown direction {direction!r}.")
        if amount <= 0:
            raise UnbalancedJournal(f"An entry amount must be positive, got {amount}.")

    debits = sum(amount for _, direction, amount in entries if direction == Direction.DEBIT)
    credits = sum(amount for _, direction, amount in entries if direction == Direction.CREDIT)
    if debits != credits:
        raise UnbalancedJournal(f"Debits {debits} do not equal credits {credits}.")


def _allocate_sequences(count: int) -> list[int]:
    """Reserve `count` values from the entry sequence.

    A sequence rather than `MAX(seq) + 1`: the latter needs a lock over the whole
    table, and two concurrent postings that each read the same maximum would
    collide on the unique index.
    """
    with connection.cursor() as cursor:
        # No `ORDER BY` is needed: `nextval` is called once per row of
        # `generate_series`, and the target list already yields ascending values.
        # Entry order within one journal carries no meaning, and `seq` uniqueness
        # is enforced by the unique index rather than by this ordering.
        cursor.execute(
            "SELECT nextval(%s) FROM generate_series(1, %s)",
            [ENTRY_SEQUENCE, count],
        )
        return [row[0] for row in cursor.fetchall()]


def constraint_name(exc: IntegrityError) -> str | None:
    """The name of the constraint an `IntegrityError` violated, or `None`.

    PostgreSQL reports the violated constraint on the diagnostic, so a caller can
    tell a collision on one index from a collision on another. Without this every
    unique violation looks alike, and a lost race on "one withdrawal in flight"
    would be misreported as a replayed idempotency key.
    """
    cause = exc.__cause__
    if getattr(cause, "sqlstate", None) != "23505":
        return None
    diag = getattr(cause, "diag", None)
    return getattr(diag, "constraint_name", None)


def _is_duplicate_journal(exc: IntegrityError) -> bool:
    """True only for a collision on the idempotency key.

    Any `23505` was previously treated as a duplicate journal, so a `seq`
    collision would have surfaced as `DuplicateJournal` and then raised
    `DoesNotExist` from the lookup. The constraint name distinguishes them.
    """
    return constraint_name(exc) == IDEMPOTENCY_KEY_CONSTRAINT


def _existing_journal(idempotency_key: str) -> LedgerTransaction:
    """Return the journal that won the race, or raise `DuplicateJournal`.

    `.first()` because under a non-READ-COMMITTED isolation level the winning row
    may not be visible yet; a duplicate is still a duplicate.
    """
    journal = LedgerTransaction.objects.filter(idempotency_key=idempotency_key).first()
    if journal is None:  # pragma: no cover - only under an unusual isolation level
        raise DuplicateJournal(idempotency_key, None)
    return journal


# --- derived figures ---------------------------------------------------------

# "Credits minus debits" as one expression. Every ledger balance is defined
# that way, so the rule is written once here and reused by `account_balance`
# and by the wallet summary, rather than restated as two `Sum` filters in each.
#
# An unknown direction contributes NULL rather than counting as a debit: the
# `When` arms cover only the two legal values, so the expression cannot silently
# invert a mistyped line. `ledger_entry_direction_is_known` makes that
# unreachable, and this keeps the arithmetic honest even if it were not.
SIGNED_AMOUNT = Case(
    When(direction=Direction.CREDIT, then=F("amount")),
    When(direction=Direction.DEBIT, then=-F("amount")),
    output_field=BigIntegerField(),
)


def account_balance(account: LedgerAccount) -> int:
    """Return total credits minus total debits for one account.

    An account with no entries balances to zero, which is why the function
    answers for a freshly created account instead of raising.
    """
    return account.entries.aggregate(balance=Sum(SIGNED_AMOUNT))["balance"] or 0


def commission_split(amount: int, rate_percent: int = DEFAULT_COMMISSION_RATE) -> tuple[int, int]:
    """Split a quest payment into (adventurer net, platform commission).

    Computes `commission = round_half_up(P * c)` and `net = P - commission`.
    Half-up rounding is used rather than floor rounding — for example,
    `P = 33 333` at 10% gives `round_half_up(3 333.3) = 3 333` — because
    flooring would quietly under-pay the platform on half of all legal amounts,
    which is a value discrepancy rather than a rounding detail.

    Conservation still holds exactly: `net` is the remainder, so the two parts
    always sum to `amount` and no fraction is created or destroyed.

    The rate is bounded because the formula only means anything inside 0..100. A
    rate above 100 would return a negative net, and a negative rate a negative
    commission; both are refusals rather than arithmetic that `post_journal`
    would later reject for a reason that points at the wrong place.
    """
    if amount < 0:
        raise ValueError("A quest payment cannot be negative.")
    if not 0 <= rate_percent <= 100:
        raise ValueError(f"A commission rate must be between 0 and 100, got {rate_percent}.")
    commission = (amount * rate_percent + 50) // 100
    return amount - commission, commission
