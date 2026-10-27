"""The withdrawal state machine.

The whole design turns on one asymmetry the platform cannot escape: it can tell a
definite rejection from an acceptance, but it cannot tell a failed payout from a
lost response. So a timeout is `unknown`, not `failed`, and funds in `unknown`
stay in `WITHDRAWAL_CLEARING` until a callback or an Admin reconciliation says
which it was. Reversing on a timeout would refund a payout the bank had already
made, allowing the same funds to be paid out twice.

The reserve is posted before the gateway is called and inside the same
transaction as the balance check, with the available account locked. That is what
makes "the same balance cannot be withdrawn twice" true: a second request blocks
on the lock, then reads the post-reserve balance.

The gateway is not called here. `submit` takes the gateway's answer as an
already-normalised `PayoutResult`, so this module owns the states and the ledger
while the adapter owns the network — which is what keeps `PayoutOutcome.UNKNOWN`
meaning "the platform does not know" rather than "the request failed".
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.exceptions import ApiError
from apps.accounts.models import User
from apps.audit.models import AuditAction, AuditLog
from apps.wallet.ledger import (
    Direction,
    EventType,
    ReferenceType,
    account_balance,
    constraint_name,
    external_gateway_account,
    journal_key,
    post_journal,
    user_available_account,
    withdrawal_clearing_account,
)
from apps.wallet.models import (
    IN_FLIGHT_CONSTRAINT,
    IN_FLIGHT_STATUSES,
    MIN_WITHDRAWAL_AMOUNT,
    LedgerAccount,
    WebhookDisposition,
    Withdrawal,
    WithdrawalStatus,
)


class PayoutOutcome(Enum):
    """What the gateway said, reduced to the three things it can mean.

    `UNKNOWN` is not an error case bolted on: it is the honest answer when the
    platform does not know, and it is the only outcome that leaves money in
    clearing.
    """

    ACCEPTED = "accepted"
    REJECTED = "rejected"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class PayoutResult:
    """One gateway answer, already normalised by the provider adapter."""

    outcome: PayoutOutcome
    provider_reference: str | None = None
    failure_reason: str = ""
    failure_detail: str = ""


@dataclass(frozen=True)
class Destination:
    """Where the money goes. The full number never leaves this object."""

    bank_code: str
    account_number: str
    account_holder_name: str

    @property
    def last4(self) -> str:
        """Return the last four digits of the bank account number."""
        return self.account_number[-4:]

    def masked(self) -> dict[str, str]:
        """Return the destination details with the account number masked."""
        return {
            "bank_code": self.bank_code,
            "account_number": f"••••••{self.last4}",
            "account_holder_name": self.account_holder_name,
        }


def request_withdrawal(
    *,
    user: User,
    amount: int,
    destination: Destination,
    idempotency_key: str,
) -> Withdrawal:
    """Reserve the funds and record the request, before any gateway call.

    Returns the withdrawal in `reserved`. The caller then calls `submit`, which
    may move it to `submitted`, `failed`, or `unknown`; those three are the only
    states a gateway answer can produce.
    """
    if amount < MIN_WITHDRAWAL_AMOUNT:
        raise ApiError(
            "VALIDATION_ERROR",
            f"A withdrawal must be at least {MIN_WITHDRAWAL_AMOUNT} rupiah.",
        )

    # The key is globally unique in the database, so a row found here may belong
    # to somebody else. It is compared against the caller before anything is
    # returned: a second user reusing a key must not receive the first user's
    # amount, destination, or status.
    existing = Withdrawal.objects.filter(idempotency_key=idempotency_key).first()
    if existing is not None:
        return _replay(existing, user, amount, destination)

    try:
        with transaction.atomic():
            wallet = user.wallet
            available = LedgerAccount.objects.select_for_update().get(
                pk=user_available_account(user).pk
            )
            # Checked before the balance, because a user whose money is already
            # in flight does have the funds — answering "insufficient balance"
            # would describe the wrong problem and invite them to top up.
            if Withdrawal.objects.filter(wallet=wallet, status__in=IN_FLIGHT_STATUSES).exists():
                raise ApiError(
                    "WITHDRAWAL_IN_PROGRESS",
                    "Another withdrawal is still in progress.",
                )
            if account_balance(available) < amount:
                raise ApiError(
                    "INSUFFICIENT_BALANCE",
                    "The available balance does not cover this withdrawal.",
                    on="withdrawal",
                )

            withdrawal = Withdrawal.objects.create(
                wallet=wallet,
                amount=amount,
                bank_code=destination.bank_code,
                account_number_last4=destination.last4,
                account_holder_name=destination.account_holder_name,
                idempotency_key=idempotency_key,
                status=WithdrawalStatus.REQUESTED,
            )
            journal = post_journal(
                event_type=EventType.WITHDRAWAL_RESERVE,
                idempotency_key=journal_key(
                    EventType.WITHDRAWAL_RESERVE, "withdrawal", withdrawal.id
                ),
                entries=[
                    (available, Direction.DEBIT, amount),
                    (withdrawal_clearing_account(), Direction.CREDIT, amount),
                ],
                reference=(ReferenceType.WITHDRAWAL, withdrawal.id),
            )
            withdrawal.status = WithdrawalStatus.RESERVED
            withdrawal.ledger_transaction = journal
            withdrawal.save(update_fields=["status", "ledger_transaction"])
            AuditLog.objects.create(
                actor=user,
                action=AuditAction.WITHDRAWAL_RESERVED,
                object_type="withdrawal",
                object_id=withdrawal.id,
                metadata={"amount": amount, "destination": destination.masked()},
            )
    except IntegrityError as exc:
        # Two concurrent requests race here. Which constraint broke says what
        # happened, and the two cases need different answers:
        #
        # * `one_withdrawal_in_flight_per_wallet` — a *different* key lost the race
        #   for the same wallet. There is no row to replay, so the honest answer is
        #   the same 409 the pre-check would have given. Treating this as a replay
        #   lookup would find nothing and re-raise a 500.
        # * the idempotency key — the same request arrived twice, so replay it.
        violated = constraint_name(exc)
        if violated == IN_FLIGHT_CONSTRAINT:
            raise ApiError(
                "WITHDRAWAL_IN_PROGRESS",
                "Another withdrawal is still in progress.",
            ) from exc

        winner = Withdrawal.objects.filter(idempotency_key=idempotency_key).first()
        if winner is None:
            raise
        replayed = _replay(winner, user, amount, destination)
        return replayed

    return withdrawal


def submit(withdrawal: Withdrawal, result: PayoutResult) -> Withdrawal:
    """Apply one gateway answer to a reserved withdrawal.

    Called once per submission. `ACCEPTED` stores the provider reference and
    moves to `submitted`; `REJECTED` posts the reversal and moves to `failed`;
    `UNKNOWN` moves to `unknown` and leaves the funds where they are.

    Each handler reads the status under the lock and decides there, so a repeated
    answer is idempotent rather than an error. The instance passed in is only used
    for its id.
    """
    if result.outcome is PayoutOutcome.ACCEPTED:
        if not result.provider_reference:
            # A submitted withdrawal must carry a unique provider reference so
            # reconciliation can match against it. An acceptance without one is
            # an unreadable answer, not an acceptance, so it takes the same
            # route as a timeout: `unknown`, funds in clearing, and a human
            # looks. Recording it as `submitted` would create an anchorless row
            # nothing can reconcile.
            return mark_unknown(withdrawal, reason="accepted_without_reference")
        return _accept(withdrawal, result)
    if result.outcome is PayoutOutcome.REJECTED:
        return fail_at_submission(
            withdrawal,
            reason=result.failure_reason or "rejected_by_provider",
            detail=result.failure_detail,
        )
    return mark_unknown(withdrawal, reason="gateway_timeout")


@dataclass(frozen=True)
class _Move:
    """One legal state transition, declared rather than restated in five functions.

    `sources` is the set of states this move may leave and `done` is the set where
    it has already happened. Keeping both sets in one place makes the state
    machine explicit and easy to audit.
    """

    verb: str
    sources: frozenset[str]
    done: frozenset[str]
    audit: str


_SETTLE = _Move(
    verb="be settled",
    sources=frozenset({WithdrawalStatus.SUBMITTED, WithdrawalStatus.UNKNOWN}),
    done=frozenset({WithdrawalStatus.SETTLED}),
    audit=AuditAction.WITHDRAWAL_SETTLED,
)

_FAIL = _Move(
    verb="be failed",
    sources=frozenset({WithdrawalStatus.SUBMITTED, WithdrawalStatus.UNKNOWN}),
    done=frozenset({WithdrawalStatus.FAILED}),
    audit=AuditAction.WITHDRAWAL_FAILED,
)

#: The synchronous sandbox case: a rejection that arrives in the same call as
#: the submission, so the row never reached `submitted`.
_FAIL_AT_SUBMISSION = _Move(
    verb="be failed",
    sources=_FAIL.sources | {WithdrawalStatus.RESERVED},
    done=_FAIL.done,
    audit=_FAIL.audit,
)

_UNKNOWN = _Move(
    verb="become unknown",
    sources=frozenset({WithdrawalStatus.RESERVED, WithdrawalStatus.SUBMITTED}),
    done=frozenset({WithdrawalStatus.UNKNOWN}),
    # On `unknown`, `withdrawal_submitted` is not written and
    # `payment_reconciliation_required` is audited instead. Using the standard
    # audit action ensures the escalation row appears in audit history queries.
    #
    # A payout callback that normalises a stranded `reserved` row does audit this
    # and then, in the same request, audits the resolution. That pair is honest
    # history rather than a false alarm: the platform did not know the outcome, and
    # then it did. Suppressing the first row would mean the escalation is missing
    # exactly when a row genuinely stays unknown.
    audit=AuditAction.PAYMENT_RECONCILIATION_REQUIRED,
)

_SUBMIT = _Move(
    verb="be submitted",
    sources=frozenset({WithdrawalStatus.RESERVED, WithdrawalStatus.UNKNOWN}),
    done=frozenset(
        {
            WithdrawalStatus.SUBMITTED,
            WithdrawalStatus.SETTLED,
            WithdrawalStatus.FAILED,
        }
    ),
    audit=AuditAction.WITHDRAWAL_SUBMITTED,
)


def _move(
    withdrawal: Withdrawal,
    move: _Move,
    apply: Callable[[Withdrawal], tuple[list[str], dict[str, object]]],
) -> Withdrawal:
    """Run one transition: lock, decide, apply, audit — in that order.

    Every transition has the same preamble, and having it once is what keeps them
    from disagreeing. `apply` owns the journal and the field writes,
    so nothing money-related is hidden inside this runner.
    """
    with transaction.atomic():
        locked = _lock(withdrawal.pk)

        # `done` first: a repeated callback returns the current state so the
        # webhook handler can answer with `200 duplicate`.
        if locked.status in move.done:
            return locked
        if locked.status not in move.sources:
            raise ApiError(
                "WITHDRAWAL_NOT_RECONCILABLE",
                f"A {locked.status} withdrawal cannot {move.verb}.",
            )

        fields, metadata = apply(locked)
        locked.save(update_fields=fields)
        AuditLog.objects.create(
            actor=None,
            action=move.audit,
            object_type="withdrawal",
            object_id=locked.id,
            metadata=metadata,
        )

    return locked


def settle(withdrawal: Withdrawal) -> Withdrawal:
    """The gateway confirmed the transfer: clearing pays the gateway boundary.

    Reachable from `submitted` and from `unknown`, because a callback that arrives
    after a timeout is the normal way an `unknown` withdrawal resolves.

    The status is read under the lock, not from the instance passed in. A
    duplicate callback then returns the settled row instead of posting a second
    journal, hitting the unique key, and surfacing an uncaught `DuplicateJournal`
    as a 500.
    """

    def apply(row: Withdrawal) -> tuple[list[str], dict[str, object]]:
        """Post the settlement journal and mark the withdrawal settled."""
        post_journal(
            event_type=EventType.WITHDRAWAL_SETTLE,
            idempotency_key=journal_key(EventType.WITHDRAWAL_SETTLE, "withdrawal", row.id),
            entries=[
                (withdrawal_clearing_account(), Direction.DEBIT, row.amount),
                (external_gateway_account(), Direction.CREDIT, row.amount),
            ],
            reference=(ReferenceType.WITHDRAWAL, row.id),
        )
        row.status = WithdrawalStatus.SETTLED
        row.settled_at = timezone.now()
        return ["status", "settled_at"], {"amount": row.amount}

    return _move(withdrawal, _SETTLE, apply)


def fail(withdrawal: Withdrawal, *, reason: str, detail: str = "") -> Withdrawal:
    """A definite rejection after submission: return the funds exactly once.

    Reachable from `submitted` and `unknown` only. A rejection that arrives in the
    same call as the submission uses `fail_at_submission`, because that transition
    has a different legal source set and the platform must never confuse it with
    "the gateway was dispatched and the process died" — reversing that row would
    refund a payout the bank may already have made.
    """
    return _move(withdrawal, _FAIL, _apply_failure(reason, detail))


def fail_at_submission(withdrawal: Withdrawal, *, reason: str, detail: str = "") -> Withdrawal:
    """Handle a rejection returned synchronously during gateway submission.

    The only path where `reserved` may become `failed`, which is why it is a
    separate entry point rather than a flag: a reconciler cannot reach it by
    passing the wrong argument.
    """
    return _move(withdrawal, _FAIL_AT_SUBMISSION, _apply_failure(reason, detail))


def _apply_failure(
    reason: str, detail: str
) -> Callable[[Withdrawal], tuple[list[str], dict[str, object]]]:
    """The shared body of both failure transitions.

    They differ only in which states they may leave, so the journal, the field
    writes, and the metadata live here once and each entry point supplies its own
    `_Move`.
    """

    def apply(row: Withdrawal) -> tuple[list[str], dict[str, object]]:
        """Post the reversal journal and record the failure reason."""
        _post_reversal(row)
        row.status = WithdrawalStatus.FAILED
        row.failure_reason = reason
        row.failure_detail = detail
        row.settled_at = timezone.now()
        return (
            ["status", "failure_reason", "failure_detail", "settled_at"],
            {"amount": row.amount, "failure_reason": reason},
        )

    return apply


def _post_reversal(row: Withdrawal) -> None:
    """Return the reserved funds to the caller, exactly once per withdrawal id."""
    post_journal(
        event_type=EventType.WITHDRAWAL_REVERSAL,
        idempotency_key=journal_key(EventType.WITHDRAWAL_REVERSAL, "withdrawal", row.id),
        entries=[
            (withdrawal_clearing_account(), Direction.DEBIT, row.amount),
            (user_available_account(row.wallet.user), Direction.CREDIT, row.amount),
        ],
        reference=(ReferenceType.WITHDRAWAL, row.id),
    )


def _accept(withdrawal: Withdrawal, result: PayoutResult) -> Withdrawal:
    """Record the gateway's acceptance.

    The `provider_reference` column is guarded directly, not the status: an
    `unknown` row is also post-acceptance and already carries the anchor, so a
    second acceptance arriving after a timeout must not overwrite it. That column
    is what admin reconciliation and the payout webhook handler match against,
    and a mutated anchor is the same family of defect as reversing a payout the
    bank already made.
    """

    def apply(row: Withdrawal) -> tuple[list[str], dict[str, object]]:
        """Store or audit the provider reference and mark the row submitted."""
        incoming = result.provider_reference
        if row.provider_reference is None:
            row.provider_reference = incoming
        elif incoming != row.provider_reference:
            # Two identifiers for one payout is a contradiction the platform
            # cannot resolve alone, so it is escalated rather than overwritten.
            AuditLog.objects.create(
                actor=None,
                action=AuditAction.PAYMENT_RECONCILIATION_REQUIRED,
                object_type="withdrawal",
                object_id=row.id,
                metadata={
                    "amount": row.amount,
                    "reason": "provider_reference_conflict",
                    "kept": row.provider_reference,
                    "received": incoming,
                },
            )
        row.status = WithdrawalStatus.SUBMITTED
        return ["status", "provider_reference"], {
            "amount": row.amount,
            "provider_reference": row.provider_reference,
        }

    return _move(withdrawal, _SUBMIT, apply)


def mark_unknown(withdrawal: Withdrawal, *, reason: str = "") -> Withdrawal:
    """Record that the platform does not know the outcome, and escalate.

    This is the reconciler's entry point, and it is the honest exit for a row that
    is `reserved` with no `provider_reference`: the gateway was dispatched and the
    process died before anything was recorded. That row cannot be failed (the
    payout may have happened) and cannot be settled (nothing confirmed it), so it
    moves to `unknown`, where funds stay in clearing.

    The documented reconciliation protocol is therefore:

        reserved --mark_unknown--> unknown --settle|fail--> settled|failed

    A reconciler never fabricates a `PayoutResult` to reach this state, and never
    reverses funds on a timeout.
    """

    def apply(row: Withdrawal) -> tuple[list[str], dict[str, object]]:
        """Mark the withdrawal as `unknown` and attach the escalation reason."""
        row.status = WithdrawalStatus.UNKNOWN
        return ["status"], {"amount": row.amount, "reason": reason}

    return _move(withdrawal, _UNKNOWN, apply)


def apply_payout_callback(
    withdrawal: Withdrawal,
    *,
    settled: bool,
    failure_reason: str = "",
) -> str:
    """Resolve a terminal payout callback under a row lock and return its disposition.

    Centralises the callback transition table inside the withdrawal state machine
    so the webhook handler does not re-encode which states are terminal or
    contradictory. Locking the row first prevents a race between a concurrent
    reconciliation and an incoming callback.

    A callback arriving while the row is still `reserved` means the gateway
    accepted the payout before the local submission write completed; the row is
    normalised through `unknown` first so the audit trail records both the
    uncertainty and its resolution.
    """
    with transaction.atomic():
        locked = _lock(withdrawal.pk)

        if locked.status == WithdrawalStatus.RESERVED:
            locked = mark_unknown(locked, reason="payout_callback_before_submission")

        if settled:
            if locked.status in _FAIL.done:
                return WebhookDisposition.SETTLED_AFTER_FAILURE
            if locked.status in _SETTLE.done:
                return WebhookDisposition.DUPLICATE
            settle(locked)
            return WebhookDisposition.APPLIED_SETTLED

        if locked.status in _SETTLE.done:
            return WebhookDisposition.FAILURE_AFTER_SETTLEMENT
        if locked.status in _FAIL.done:
            return WebhookDisposition.DUPLICATE_UNSETTLED

        fail(
            locked,
            reason=failure_reason or "rejected_by_provider",
            detail="Reported by the provider's payout callback.",
        )
        return WebhookDisposition.APPLIED_UNSETTLED


def _lock(withdrawal_id: uuid.UUID) -> Withdrawal:
    """Re-read the row under a lock, so two callbacks cannot both act on it."""
    return Withdrawal.objects.select_for_update().get(pk=withdrawal_id)


def _replay(existing: Withdrawal, user: User, amount: int, destination: Destination) -> Withdrawal:
    """Answer a repeated request with the original, or refuse a changed one.

    Client retries reuse the idempotency key, so the same key must return the
    same withdrawal. Three things are checked before that is allowed:

    * the row belongs to the caller — the key is globally unique, so a second user
      reaching another user's row would leak an amount, a masked destination and a
      status that are none of their business;
    * the amount matches;
    * the destination matches, including the holder name.

    The account number is compared on its last four digits only, because that is
    all this table keeps. The full body is fingerprinted at the HTTP layer by
    `apps.accounts.idempotency`, which sees the whole request; this check is the
    business-identity guard behind it, not a replacement for it.
    """
    if existing.wallet.user_id != user.pk:
        raise ApiError(
            "IDEMPOTENCY_KEY_REUSED",
            "This Idempotency-Key was already used for a different request.",
        )
    if (
        existing.amount != amount
        or existing.bank_code != destination.bank_code
        or existing.account_number_last4 != destination.last4
        or existing.account_holder_name != destination.account_holder_name
    ):
        raise ApiError(
            "IDEMPOTENCY_KEY_REUSED",
            "This Idempotency-Key was already used for a different request.",
        )
    return existing
