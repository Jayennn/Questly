"""Escrow services: hold, release, and refund.

Three operations, each one journal and one state change, in one transaction. The
order is always the same and it matters:

1. Lock the `ESCROW_HOLD` row with `select_for_update`, so two concurrent
   confirmations cannot both see `held`.
2. Check the state, refusing a hold that already resolved.
3. Post the journal, which is itself atomic and whose idempotency key is the
   second guard.
4. Move the status.

The lock is what makes the balance check meaningful: `select_for_update` on the
giver's available account serialises two concurrent holds, so the second one sees
the first one's debit instead of the balance that existed before it. Without it
both would read the same available figure and both would pass, causing a
double-spend.

Errors are `ApiError` instances carrying the catalogue code, so a view maps
them without restating which HTTP status belongs to which code.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from django.db import transaction
from django.utils import timezone

from apps.accounts.exceptions import ApiError
from apps.accounts.models import User
from apps.audit.models import AuditAction, AuditLog
from apps.escrow.models import EscrowHold, EscrowStatus
from apps.wallet.ledger import (
    Direction,
    EventType,
    ReferenceType,
    account_balance,
    commission_account,
    commission_split,
    escrow_account,
    journal_key,
    post_journal,
    user_available_account,
)
from apps.wallet.models import LedgerAccount


@dataclass(frozen=True)
class Release:
    """What a release paid out, so the caller can state the split."""

    net: int
    commission: int
    journal_id: uuid.UUID


@dataclass(frozen=True)
class Refund:
    """What a refund did, including the case where it deliberately did nothing.

    `posted` is `False` for an idempotent no-op when the hold was already
    resolved, so a caller can distinguish "the money moved" from "it had
    already moved" without inferring it from an exception.
    """

    journal_id: uuid.UUID | None
    status: EscrowStatus
    amount: int

    @property
    def posted(self) -> bool:
        """Whether this call moved money, derived rather than stored.

        A posted refund always has a journal and a no-op never does, so storing
        the flag as well would let the two disagree.
        """
        return self.journal_id is not None


def hold(
    *,
    giver: User,
    quest_id: uuid.UUID,
    amount: int,
) -> EscrowHold:
    """Commit `amount` of the giver's available balance to one quest.

    The available account is locked before its balance is read, so a second hold
    cannot spend money the first has already taken. Publishing a quest with
    insufficient funds raises `402 INSUFFICIENT_BALANCE`, which is a different
    status from the withdrawal endpoint's `400` for the same code — the
    catalogue resolves that from the operation name.
    """
    if amount <= 0:
        raise ApiError("VALIDATION_ERROR", "A quest payment must be positive.")

    with transaction.atomic():
        available = user_available_account(giver)
        # Re-select with the lock: `user_available_account` may have just created
        # the row, and an unlocked instance cannot guard a concurrent debit.
        available = LedgerAccount.objects.select_for_update().get(pk=available.pk)

        if account_balance(available) < amount:
            raise ApiError(
                "INSUFFICIENT_BALANCE",
                "The available balance does not cover this quest payment.",
                # This code is registered with two HTTP statuses, and
                # publishing a quest uses the `402` path.
                on="quest_publish",
            )

        escrow = escrow_account(quest_id, giver=giver)
        journal = post_journal(
            event_type=EventType.ESCROW_HOLD,
            idempotency_key=journal_key(EventType.ESCROW_HOLD, "quest", quest_id),
            entries=[
                (available, Direction.DEBIT, amount),
                (escrow, Direction.CREDIT, amount),
            ],
            reference=(ReferenceType.QUEST, quest_id),
        )
        record = EscrowHold.objects.create(
            quest_id=quest_id,
            giver=giver,
            ledger_account=escrow,
            amount=amount,
            status=EscrowStatus.HELD,
        )
        AuditLog.objects.create(
            actor=giver,
            action=AuditAction.ESCROW_HELD,
            object_type="quest",
            object_id=quest_id,
            metadata={
                "payment_amount": amount,
                "ledger_transaction_id": str(journal.id),
            },
        )

    return record


def release(*, quest_id: uuid.UUID, adventurer: User) -> Release:
    """Pay a completed quest: the Adventurer's net plus the platform commission.

    One `escrow_release` journal with two credit lines, not a release plus a
    separate `commission` event — a standalone commission posting would credit
    the platform twice.

    The lock is taken *inside* the transaction: `select_for_update` in autocommit
    raises `TransactionManagementError`, so a lock taken before the block would
    make this a 500 in production while passing under pytest's wrapping
    transaction.
    """
    with transaction.atomic():
        hold = _locked_hold(quest_id)
        _require_held(hold)

        net, commission = commission_split(hold.amount)
        journal = post_journal(
            event_type=EventType.ESCROW_RELEASE,
            idempotency_key=journal_key(EventType.ESCROW_RELEASE, "quest", quest_id),
            entries=[
                (hold.ledger_account, Direction.DEBIT, hold.amount),
                (user_available_account(adventurer), Direction.CREDIT, net),
                (commission_account(), Direction.CREDIT, commission),
            ],
            reference=(ReferenceType.QUEST, quest_id),
        )
        _resolve(hold, EscrowStatus.RELEASED)
        AuditLog.objects.create(
            actor=adventurer,
            action=AuditAction.ESCROW_RELEASED,
            object_type="quest",
            object_id=quest_id,
            # Key names read by the Admin audit log view.
            metadata={
                "payment_amount": hold.amount,
                "platform_commission": commission,
                "adventurer_net": net,
                "ledger_transaction_id": str(journal.id),
            },
        )

    return Release(net=net, commission=commission, journal_id=journal.id)


def refund(*, quest_id: uuid.UUID, reason: str = "", idempotent: bool = False) -> Refund:
    """Return a quest's escrow in full, with no commission.

    A failed quest earns the platform nothing, so there is no commission line.

    `idempotent` is for the Admin-delete path, where if the hold is already
    `refunded` or `released`, the operation is a no-op that returns the current
    state. Without it the caller would have to catch `ESCROW_ALREADY_RELEASED`
    and reinterpret it, which is the duplication this module exists to prevent.

    A non-idempotent refund still refuses a resolved hold, because a caller that
    expected to refund and finds it released has a bug.
    """
    with transaction.atomic():
        hold = _locked_hold(quest_id)

        if idempotent and hold.status != EscrowStatus.HELD:
            # No entry is posted and the current state is reported when no
            # escrow movement is needed.
            return Refund(
                journal_id=None,
                status=EscrowStatus(hold.status),
                amount=hold.amount,
            )

        _require_held(hold)

        journal = post_journal(
            event_type=EventType.ESCROW_REFUND,
            idempotency_key=journal_key(EventType.ESCROW_REFUND, "quest", quest_id),
            entries=[
                (hold.ledger_account, Direction.DEBIT, hold.amount),
                (user_available_account(hold.giver), Direction.CREDIT, hold.amount),
            ],
            reference=(ReferenceType.QUEST, quest_id),
        )
        _resolve(hold, EscrowStatus.REFUNDED)
        AuditLog.objects.create(
            actor=None,
            action=AuditAction.ESCROW_REFUNDED,
            object_type="quest",
            object_id=quest_id,
            metadata={
                "payment_amount": hold.amount,
                "ledger_transaction_id": str(journal.id),
                "reason": reason,
            },
        )

    return Refund(
        journal_id=journal.id,
        status=EscrowStatus.REFUNDED,
        amount=hold.amount,
    )


def _locked_hold(quest_id: uuid.UUID) -> EscrowHold:
    """The hold for one quest, locked for the rest of the transaction.

    `select_for_update` inside the caller's `atomic()` block is what makes
    "check the state, then post" safe: a second release blocks here until the
    first commits, then reads `released` and is refused.
    """
    try:
        return EscrowHold.objects.select_for_update().get(quest_id=quest_id)
    except EscrowHold.DoesNotExist as exc:
        raise ApiError("RESOURCE_NOT_FOUND", "No escrow exists for this quest.") from exc


def _require_held(hold: EscrowHold) -> None:
    """Verify that the escrow hold is still in the held state before moving funds."""
    if hold.status != EscrowStatus.HELD:
        raise ApiError(
            "ESCROW_ALREADY_RELEASED",
            f"This quest's escrow is already {hold.status}.",
        )


def _resolve(hold: EscrowHold, status: EscrowStatus) -> None:
    """Transition the escrow hold to its resolved status and stamp `released_at`."""
    hold.status = status
    hold.released_at = timezone.now()
    hold.save(update_fields=["status", "released_at"])
