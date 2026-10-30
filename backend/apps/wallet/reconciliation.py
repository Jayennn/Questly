"""The operator path for a withdrawal the platform cannot settle by itself.

A payout that left without a confirmation is the one state no automatic rule may
decide. The money may have arrived or it may not, and both wrong answers are
expensive: refunding a transfer the bank made pays the same person twice, and
settling one it did not takes the user's money. So the funds stay in clearing and
the state is resolved by evidence — a gateway callback, or an operator who names
the statement line they read.

This module owns the operator half. It adds no new way to move money: a decision
runs the same transition a callback runs, and the only thing added is the record of
who decided it, on what evidence, and why.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import TypedDict

from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.accounts.exceptions import ApiError
from apps.accounts.models import User
from apps.audit.models import AuditAction, AuditLog
from apps.wallet import withdrawals as machine
from apps.wallet.models import Withdrawal, WithdrawalStatus
from config.canonical import iso_utc

#: How long an operator may keep gathering evidence before a decision is required.
#: This is the window the product decided on, not a knob: its purpose is to stop an
#: unknown payout from being carried indefinitely.
WINDOW_HOURS = 72

#: How many inconclusive attempts are allowed before a decision is required.
MAX_INCONCLUSIVE_ATTEMPTS = 5

#: The answer an operator gives while they still do not know. It moves nothing.
STILL_UNKNOWN = "still_unknown"

#: The whole set of decisions, closed so that a client can branch on it.
OUTCOMES = frozenset({"settled", "failed", STILL_UNKNOWN})

#: The decisions that name a terminal state, and therefore require evidence.
TERMINAL_OUTCOMES = frozenset({"settled", "failed"})

#: The reason recorded when an operator concludes the payout never arrived. It is a
#: value clients already know, because a new one would change what a client must
#: handle merely because a human made the call instead of the gateway.
REASON_FOR_A_RECONCILED_FAILURE = "rejected_by_provider"

#: How much of the operator's note the withdrawal row can keep. The whole note is
#: recorded in the audit trail; the row keeps as much as its column allows.
FAILURE_DETAIL_LIMIT = 255


class ReconciliationState(TypedDict):
    """What the platform knows about one withdrawal's reconciliation.

    One shape serves both readers — the owner's history and the operator's queue —
    so the two can never disagree about how many attempts there have been or when
    the window closes.
    """

    open_since: datetime
    attempts: int
    next_attempt_at: datetime | None
    window_expires_at: datetime


def window_for(withdrawal: Withdrawal) -> datetime:
    """Return the moment the reconciliation window closes for this withdrawal.

    The window starts when the withdrawal was requested, not when it became
    unknown, because an operator should not be able to extend the platform's
    uncertainty by noticing it late.
    """
    return withdrawal.requested_at + timedelta(hours=WINDOW_HOURS)


def opened_at(withdrawal: Withdrawal) -> datetime:
    """Return when the withdrawal was escalated for reconciliation.

    That is the moment the platform recorded that it did not know the outcome. A
    row that reached `unknown` some other way falls back to its request time, so a
    queue row always has an age rather than a hole.
    """
    escalation = (
        AuditLog.objects.filter(
            object_type="withdrawal",
            object_id=withdrawal.id,
            action=AuditAction.PAYMENT_RECONCILIATION_REQUIRED,
        )
        .order_by("created_at")
        .first()
    )
    return escalation.created_at if escalation is not None else withdrawal.requested_at


def attempts_for(withdrawal: Withdrawal) -> int:
    """Return how many inconclusive decisions this withdrawal has already had.

    The count is read from the audit trail rather than a column, because the ledger
    of decisions is what an operator and an auditor read anyway; a second store of
    the same fact could disagree with it.
    """
    return AuditLog.objects.filter(
        object_type="withdrawal",
        object_id=withdrawal.id,
        action=AuditAction.WITHDRAWAL_RECONCILED,
        metadata__outcome=STILL_UNKNOWN,
    ).count()


def state_for(withdrawal: Withdrawal) -> ReconciliationState:
    """Return the reconciliation state of one withdrawal.

    `next_attempt_at` is empty on purpose: nothing in the product decides how soon
    an operator should look again, and inventing a cadence here would be a rule the
    rest of the system does not share.
    """
    return {
        "open_since": opened_at(withdrawal),
        "attempts": attempts_for(withdrawal),
        "next_attempt_at": None,
        "window_expires_at": window_for(withdrawal),
    }


def needs_attention(*, now: datetime | None = None) -> Q:
    """Return the filter for withdrawals that need an operator today.

    Two kinds qualify. An `unknown` row is one nothing automatic can decide. A
    `submitted` row past its window is one nothing ever escalated: the platform
    accepted the instruction and then stopped hearing about it, which is invisible
    unless a queue looks for it. Waiting for someone to notice is not a control.

    The rule is expressed once, here, rather than as a list of states a caller then
    has to translate into a query: a list and the query beside it could disagree.
    """
    moment = now or timezone.now()
    return Q(status=WithdrawalStatus.UNKNOWN) | Q(
        status=WithdrawalStatus.SUBMITTED,
        requested_at__lte=moment - timedelta(hours=WINDOW_HOURS),
    )


def queue(
    *,
    statuses: list[str] | None,
    bank_code: str | None,
    requested_from: datetime | None,
    requested_to: datetime | None,
    sort: str,
) -> QuerySet[Withdrawal]:
    """Return the withdrawals an operator asked to see, newest of their kind first.

    The tie-break on the identifier keeps paging stable when two requests share a
    timestamp, which is common in a test suite and possible under load.
    """
    if statuses is None:
        rows = Withdrawal.objects.select_related("wallet__user").filter(needs_attention())
    else:
        rows = Withdrawal.objects.select_related("wallet__user").filter(status__in=statuses)
    if bank_code:
        rows = rows.filter(bank_code=bank_code)
    if requested_from is not None:
        rows = rows.filter(requested_at__gte=requested_from)
    if requested_to is not None:
        rows = rows.filter(requested_at__lte=requested_to)
    return rows.order_by(sort, "id")


def serialize_row(withdrawal: Withdrawal, *, now: datetime | None = None) -> dict[str, object]:
    """Serialise one queue row for the operator who has to decide about it.

    The destination is not repeated here: the withdrawal already masks it everywhere
    it is shown, and a work queue is not a reason to expose an account number.
    """
    moment = now or timezone.now()
    state = state_for(withdrawal)
    return {
        "id": str(withdrawal.id),
        "amount": withdrawal.amount,
        "status": withdrawal.status,
        "provider_reference": withdrawal.provider_reference,
        "requested_at": iso_utc(withdrawal.requested_at),
        "age_minutes": int((moment - withdrawal.requested_at).total_seconds() // 60),
        "reconciliation": {
            "attempts": state["attempts"],
            "next_attempt_at": None,
            "window_expires_at": iso_utc(state["window_expires_at"]),
        },
        "owner": {
            "id": str(withdrawal.wallet.user.pk),
            "full_name": withdrawal.wallet.user.full_name,
        },
        "ledger_transaction_id": str(withdrawal.ledger_transaction_id),
    }


def reconcile(
    *,
    admin: User,
    withdrawal_id: uuid.UUID,
    outcome: str,
    evidence: str,
    note: str,
) -> dict[str, object]:
    """Resolve one unknown withdrawal from the evidence the operator names.

    A terminal decision runs the same transition a gateway callback runs, so the
    journal is written by the same code and carries the same idempotency key; the
    decision is recorded beside it so a later reader knows how the platform came to
    believe it. Another attempt records that nothing was learned and moves nothing.
    """
    if outcome in TERMINAL_OUTCOMES and not evidence:
        raise ApiError(
            "VALIDATION_ERROR",
            "A terminal decision must name the evidence it rests on.",
        )

    with transaction.atomic():
        try:
            withdrawal = Withdrawal.objects.select_for_update().get(pk=withdrawal_id)
        except Withdrawal.DoesNotExist as exc:
            raise ApiError("RESOURCE_NOT_FOUND", "No such withdrawal.") from exc

        if withdrawal.status == WithdrawalStatus.SUBMITTED:
            # Accepted long ago and never reported on: escalate through the transition
            # the platform already owns, so the row an operator decided is the row the
            # state machine moved, with the escalation audited where every one is.
            if timezone.now() < window_for(withdrawal):
                raise ApiError(
                    "WITHDRAWAL_NOT_RECONCILABLE",
                    "A withdrawal submitted within its window is still expected to report.",
                )
            withdrawal = machine.mark_unknown(
                withdrawal, reason="no_callback_within_the_reconciliation_window"
            )

        if withdrawal.status != WithdrawalStatus.UNKNOWN:
            raise ApiError(
                "WITHDRAWAL_NOT_RECONCILABLE",
                f"A {withdrawal.status} withdrawal is already decided.",
            )

        if outcome == STILL_UNKNOWN and _window_is_closed(withdrawal):
            raise ApiError(
                "RECONCILIATION_WINDOW_EXPIRED",
                "The reconciliation window has closed; this decision must be terminal.",
            )

        if outcome == "settled":
            withdrawal = machine.settle(withdrawal)
        elif outcome == "failed":
            # The reason is one a client is promised, and the only one that says the
            # money never moved. That the conclusion came from a statement rather
            # than from a refusal is what the note and the evidence record, not a
            # fourth reason nobody outside this module has agreed to.
            withdrawal = machine.fail(
                withdrawal,
                reason=REASON_FOR_A_RECONCILED_FAILURE,
                detail=note[:FAILURE_DETAIL_LIMIT],
            )

        AuditLog.objects.create(
            actor=admin,
            action=AuditAction.WITHDRAWAL_RECONCILED,
            object_type="withdrawal",
            object_id=withdrawal.id,
            metadata={
                "outcome": outcome,
                "evidence_reference": evidence,
                "note": note,
                "by": str(admin.pk),
            },
        )

    return {
        "withdrawal": {
            "id": str(withdrawal.id),
            "status": withdrawal.status,
            "provider_reference": withdrawal.provider_reference,
            "settled_at": iso_utc(withdrawal.settled_at),
            "ledger_transaction_id": str(withdrawal.ledger_transaction_id),
        },
        "reconciliation": {
            "outcome": outcome,
            "evidence_reference": evidence,
            "by": str(admin.pk),
        },
    }


def _window_is_closed(withdrawal: Withdrawal) -> bool:
    """Say whether another inconclusive attempt is no longer allowed.

    Two independent limits close the window: the clock, and the number of attempts
    already spent. Either one is enough, because the point is to force a decision
    rather than to keep the question open.
    """
    if attempts_for(withdrawal) >= MAX_INCONCLUSIVE_ATTEMPTS:
        return True
    return timezone.now() >= window_for(withdrawal)
