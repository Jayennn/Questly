"""Derived wallet figures and top-up initiation.

A balance is never stored; it is derived from ledger entries. This module is the
one place that derivation is expressed for a *wallet*, so every response that
states a balance reads the same numbers. The per-account arithmetic lives in
`apps.wallet.ledger.account_balance`; this module only decides which accounts
belong to the caller and how to present the total:

* `available_balance` is credits minus debits on `USER_AVAILABLE:<caller>`.
* `held_balance` is credits minus debits on the caller's `USER_ESCROW` accounts.
  A released or refunded quest contributes zero because its escrow account was
  debited back to zero, so no status filter is needed to get this right — the
  ledger already says it. That equivalence depends on one invariant: an escrow
  account is credited once with the full payment and debited at most once with
  the full amount. `apps.escrow.services` enforces that invariant; a partial
  release would make this figure negative rather than wrong-by-status.
* `ledger_range` is the lowest and highest `seq` among the entries the figures
  were aggregated from, so a client can see which window produced the number.

Two additional figures are deliberately omitted here:

* `clearing_balance` is the caller's share of `WITHDRAWAL_CLEARING` for
  withdrawals in `reserved`, `submitted`, or `unknown`. The figure is
  recoverable from the journal — a reserve debits the caller's `USER_AVAILABLE`
  and credits `WITHDRAWAL_CLEARING`, and the journal header carries
  `reference_type`/`reference_id` — but only by joining those references to the
  `Withdrawal` rows, because the clearing account itself is one system account
  with no per-user attribution. Netting the journal alone would answer "money
  in flight" without knowing which withdrawals are still in a clearing state.
* `total_balance` is `available + held`, so it belongs to the response that
  renders both, not to the derivation.

Authentication and profile responses use one merged `ledger_range`, which is
what this module returns; the dedicated wallet summary endpoint additionally
computes `available_ledger_range` and `held_ledger_range` separately.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from datetime import timedelta

from django.db.models import Count, Max, Min, Q, Sum
from django.utils import timezone

from apps.accounts.exceptions import ApiError
from apps.accounts.models import User
from apps.audit.models import AuditAction, AuditLog
from apps.escrow.models import EscrowHold, EscrowStatus
from apps.wallet import withdrawals
from apps.wallet.ledger import SIGNED_AMOUNT, user_available_account
from apps.wallet.models import (
    IN_FLIGHT_STATUSES,
    MAX_TOP_UP_AMOUNT,
    MIN_TOP_UP_AMOUNT,
    AccountType,
    LedgerAccount,
    LedgerEntry,
    PaymentMethod,
    PaymentStatus,
    PaymentTransaction,
    Withdrawal,
    WithdrawalStatus,
)
from apps.wallet.providers.base import PaymentProvider
from apps.wallet.withdrawals import (
    Destination,
)
from apps.wallet.withdrawals import (
    submit as submit_to_gateway,
)
from config.canonical import iso_utc

HELD_BREAKDOWN_LIMIT = 100


@dataclass(frozen=True)
class LedgerRange:
    """The ledger sequence window a balance was aggregated from."""

    from_seq: int | None
    to_seq: int | None
    entry_count: int


@dataclass(frozen=True)
class WalletSummary:
    """The derived wallet figures a response may state."""

    currency: str
    available_balance: int
    held_balance: int
    ledger_range: LedgerRange


def wallet_summary(user: User) -> WalletSummary:
    """One source of truth for derived wallet figures.

    A single aggregate answers both figures and the window they came from, so a
    caller holding fifty escrows costs the same as a caller holding none, and the
    range can never describe a different set of rows than the balances. Two
    queries could straddle a concurrent posting and report a number that no
    window produced.
    """
    totals = LedgerEntry.objects.filter(
        account__user=user,
        account__account_type__in=(AccountType.USER_AVAILABLE, AccountType.USER_ESCROW),
    ).aggregate(
        available=Sum(
            SIGNED_AMOUNT,
            filter=Q(account__account_type=AccountType.USER_AVAILABLE),
        ),
        held=Sum(
            SIGNED_AMOUNT,
            filter=Q(account__account_type=AccountType.USER_ESCROW),
        ),
        from_seq=Min("seq"),
        to_seq=Max("seq"),
        entry_count=Count("id"),
    )

    return WalletSummary(
        currency="IDR",
        available_balance=totals["available"] or 0,
        held_balance=totals["held"] or 0,
        ledger_range=LedgerRange(
            from_seq=totals["from_seq"],
            to_seq=totals["to_seq"],
            entry_count=totals["entry_count"] or 0,
        ),
    )


# --- top-up request ----------------------------------------------------------


@dataclass(frozen=True)
class TopUp:
    """A created top-up instruction and the instructions to pay it."""

    payment: PaymentTransaction
    instructions: dict[str, object]


def request_top_up(
    *,
    user: User,
    amount: int,
    payment_method: str,
    provider: PaymentProvider,
) -> TopUp:
    """Create a pending payment instruction.

    No ledger row and no balance change: money moves only when the gateway
    confirms settlement. That is what makes "the balance rises after the payment
    succeeds" and "not twice" both true.

    A gateway that returns no instructions is `503 DEPENDENCY_UNAVAILABLE`, and the
    payment row is not left behind in a usable state — a pending payment nobody can
    pay is worse than no payment at all.
    """
    if not MIN_TOP_UP_AMOUNT <= amount <= MAX_TOP_UP_AMOUNT:
        raise ApiError(
            "VALIDATION_ERROR",
            f"A top-up must be between {MIN_TOP_UP_AMOUNT} and {MAX_TOP_UP_AMOUNT} rupiah.",
        )
    if payment_method not in PaymentMethod.values:
        raise ApiError("VALIDATION_ERROR", f"Unknown payment method {payment_method!r}.")

    # The reference is minted here, before the gateway is called, so the
    # instruction the gateway creates and the payment row that stores it carry
    # the same identifier. An adapter that invented its own could never be
    # matched to the callback that settles it. `gw:` prefix plus a UUID is
    # unique by construction, so two instructions cannot collide.
    gateway_reference = f"gw:{uuid.uuid4()}"
    instructions = provider.payment_instructions(
        amount=amount, method=payment_method, reference=gateway_reference
    )
    if not instructions:
        raise ApiError(
            "DEPENDENCY_UNAVAILABLE",
            "The payment gateway did not return any payment instructions.",
        )

    payment = PaymentTransaction.objects.create(
        wallet=user.wallet,
        gateway=provider.name,
        gateway_reference=gateway_reference,
        amount=amount,
        currency="IDR",
        payment_method=payment_method,
        status=PaymentStatus.PENDING,
        expires_at=timezone.now() + timedelta(minutes=60),
    )
    return TopUp(payment=payment, instructions=instructions)


def submit_withdrawal(
    *,
    user: User,
    amount: int,
    destination: Destination,
    idempotency_key: str,
    provider: PaymentProvider,
) -> Withdrawal:
    """Reserve the funds, ask the gateway to pay them out, and apply its answer.

    The reserve is committed before the gateway is called, on purpose. Sending an
    instruction while a database transaction is open would hold a lock across a
    network call, and a reserve that is already durable is what makes the payout
    recoverable when no answer arrives at all: the money is in clearing, a row
    exists, and a reconciliation run has something to match.

    The gateway's answer decides the state the caller sees. An acceptance moves the
    withdrawal to `submitted` with the provider's reference stored, a definite
    refusal returns the money to the available balance, and anything else leaves it
    in `unknown` with the funds in clearing, because a request that may have been
    taken must not be answered as though it was not.

    The reference is derived from the row's own identifier rather than minted, so
    the payout the gateway knows, the row this platform stores, and any later
    reconciliation all name the same thing.
    """
    withdrawal = withdrawals.request_withdrawal(
        user=user,
        amount=amount,
        destination=destination,
        idempotency_key=idempotency_key,
    )
    result = provider.submit_payout(
        amount=withdrawal.amount,
        destination=destination,
        reference=f"wd:{withdrawal.id}",
        idempotency_key=idempotency_key,
    )
    return submit_to_gateway(withdrawal, result)


# --- detailed wallet and ledger read helpers ---------------------------------


def clearing_balance_for(user: User) -> int:
    """Return the caller's funds currently in withdrawal clearing."""
    total = (
        Withdrawal.objects.filter(wallet__user=user, status__in=IN_FLIGHT_STATUSES).aggregate(
            total=Sum("amount")
        )["total"]
        or 0
    )
    return int(total)


def detailed_wallet_summary(user: User) -> dict[str, object]:
    """Derive the wallet summary, including per-account windows and the held breakdown."""
    available_filter = Q(account__account_type=AccountType.USER_AVAILABLE)
    held_filter = Q(account__account_type=AccountType.USER_ESCROW)

    totals = LedgerEntry.objects.filter(
        account__user=user,
        account__account_type__in=(AccountType.USER_AVAILABLE, AccountType.USER_ESCROW),
    ).aggregate(
        available=Sum(SIGNED_AMOUNT, filter=available_filter),
        available_from_seq=Min("seq", filter=available_filter),
        available_to_seq=Max("seq", filter=available_filter),
        available_count=Count("id", filter=available_filter),
        held=Sum(SIGNED_AMOUNT, filter=held_filter),
        held_from_seq=Min("seq", filter=held_filter),
        held_to_seq=Max("seq", filter=held_filter),
        held_count=Count("id", filter=held_filter),
        latest_entry_at=Max("created_at"),
    )

    available_balance = int(totals["available"] or 0)
    held_balance = int(totals["held"] or 0)
    clearing_balance = clearing_balance_for(user)

    holds = list(
        EscrowHold.objects.filter(ledger_account__user=user, status=EscrowStatus.HELD)
        .select_related("ledger_account")
        .order_by("-held_at", "id")[: HELD_BREAKDOWN_LIMIT + 1]
    )
    truncated = len(holds) > HELD_BREAKDOWN_LIMIT
    breakdown = [
        {
            "quest_id": str(hold.quest_id),
            "quest_title": "",
            "amount": hold.amount,
            "escrow_account": hold.ledger_account.code,
            "held_at": iso_utc(hold.held_at),
            "escrow_status": hold.status,
        }
        for hold in holds[:HELD_BREAKDOWN_LIMIT]
    ]

    latest_at = totals["latest_entry_at"] or user.wallet.created_at
    return {
        "id": str(user.wallet.id),
        "currency": "IDR",
        "available_balance": available_balance,
        "held_balance": held_balance,
        "total_balance": available_balance + held_balance,
        "clearing_balance": clearing_balance,
        "available_ledger_range": asdict(
            LedgerRange(
                from_seq=totals["available_from_seq"],
                to_seq=totals["available_to_seq"],
                entry_count=totals["available_count"] or 0,
            )
        ),
        "held_ledger_range": asdict(
            LedgerRange(
                from_seq=totals["held_from_seq"],
                to_seq=totals["held_to_seq"],
                entry_count=totals["held_count"] or 0,
            )
        ),
        "held_breakdown": breakdown,
        "held_breakdown_truncated": truncated,
        "updated_at": iso_utc(latest_at),
    }


def account_window_up_to(account: LedgerAccount, up_to_seq: int) -> tuple[int, LedgerRange]:
    """Compute the balance and sequence window for `account` up to and including `up_to_seq`."""
    stats = LedgerEntry.objects.filter(account=account, seq__lte=up_to_seq).aggregate(
        balance=Sum(SIGNED_AMOUNT),
        from_seq=Min("seq"),
        to_seq=Max("seq"),
        entry_count=Count("id"),
    )
    return (
        int(stats["balance"] or 0),
        LedgerRange(
            from_seq=stats["from_seq"],
            to_seq=stats["to_seq"],
            entry_count=stats["entry_count"] or 0,
        ),
    )


def describe_ledger_entry(entry: LedgerEntry) -> str:
    """Render a human-readable English description for a ledger entry."""
    event_type = entry.transaction.event_type
    amount_formatted = f"IDR {entry.amount:,}"
    labels = {
        "top_up": f"Wallet top-up of {amount_formatted}",
        "escrow_hold": f"Escrow held for quest ({amount_formatted})",
        "escrow_release": f"Escrow payment released for quest ({amount_formatted})",
        "commission": f"Platform commission ({amount_formatted})",
        "escrow_refund": f"Escrow refunded for quest ({amount_formatted})",
        "withdrawal_reserve": f"Funds reserved for withdrawal ({amount_formatted})",
        "withdrawal_settle": f"Withdrawal settled ({amount_formatted})",
        "withdrawal_reversal": f"Withdrawal reversed to available balance ({amount_formatted})",
    }
    return labels.get(event_type, f"Ledger entry ({amount_formatted})")


def serialize_ledger_entry(entry: LedgerEntry) -> dict[str, object]:
    """Serialise one ledger entry with its running balance and ledger window."""
    balance_after, window = account_window_up_to(entry.account, entry.seq)
    tx = entry.transaction
    ref_type = tx.reference_type or None
    ref_id = str(tx.reference_id) if tx.reference_id is not None else None
    quest_id = ref_id if ref_type == "quest" else None
    return {
        "id": str(entry.id),
        "transaction_id": str(entry.transaction_id),
        "event_type": tx.event_type,
        "direction": entry.direction,
        "amount": entry.amount,
        "currency": "IDR",
        "account_code": entry.account.code,
        "balance_after": balance_after,
        "ledger_range": asdict(window),
        "quest_id": quest_id,
        "reference_type": ref_type,
        "reference_id": ref_id,
        "description": describe_ledger_entry(entry),
        "created_at": iso_utc(entry.created_at),
    }


def serialize_payment(
    payment: PaymentTransaction, *, include_polling_fields: bool = False
) -> dict[str, object]:
    """Serialise a top-up payment row for creation or polling responses."""
    data: dict[str, object] = {
        "id": str(payment.id),
        "status": payment.status,
        "amount": payment.amount,
        "currency": payment.currency,
        "payment_method": payment.payment_method,
        "gateway_reference": payment.gateway_reference,
        "expires_at": iso_utc(payment.expires_at),
        "created_at": iso_utc(payment.created_at),
        "event_seq": payment.event_seq,
    }
    if not include_polling_fields:
        return data

    data["paid_at"] = iso_utc(payment.received_at)
    data["settlement_state"] = payment.settlement_state
    if payment.status == PaymentStatus.PAID and payment.ledger_transaction_id is not None:
        user_account = user_available_account(payment.wallet.user)
        credit_entry = (
            LedgerEntry.objects.filter(
                transaction_id=payment.ledger_transaction_id,
                account=user_account,
            )
            .order_by("-seq")
            .first()
        )
        if credit_entry is not None:
            balance_after, window = account_window_up_to(user_account, credit_entry.seq)
            data["balance_after"] = balance_after
            data["ledger_range"] = asdict(window)
            return data

    summary = wallet_summary(payment.wallet.user)
    data["balance_after"] = None
    data["ledger_range"] = asdict(summary.ledger_range)
    return data


def _withdrawal_state_history(
    withdrawal: Withdrawal, *, include_actor: bool
) -> list[dict[str, object]]:
    """Build the ordered state history of a withdrawal from its timestamps and audit trail."""
    requested_ts = iso_utc(withdrawal.requested_at)
    first_item: dict[str, object] = {"state": "requested", "at": requested_ts}
    if include_actor:
        first_item["actor"] = "user"
    history: list[dict[str, object]] = [first_item]

    action_map: dict[str, tuple[str, str]] = {
        AuditAction.WITHDRAWAL_RESERVED: ("reserved", "user"),
        AuditAction.WITHDRAWAL_SUBMITTED: ("submitted", "gateway"),
        AuditAction.PAYMENT_RECONCILIATION_REQUIRED: ("unknown", "system"),
        AuditAction.WITHDRAWAL_SETTLED: ("settled", "gateway"),
        AuditAction.WITHDRAWAL_FAILED: ("failed", "gateway"),
        AuditAction.WITHDRAWAL_RECONCILED: (withdrawal.status, "admin"),
    }
    audits = AuditLog.objects.filter(object_type="withdrawal", object_id=withdrawal.id).order_by(
        "created_at", "id"
    )
    for entry in audits:
        mapped = action_map.get(entry.action)
        if mapped is None:
            continue
        state_name, default_actor = mapped
        item: dict[str, object] = {
            "state": state_name,
            "at": iso_utc(entry.created_at),
        }
        if include_actor:
            item["actor"] = "user" if entry.actor_id is not None else default_actor
        history.append(item)
    return history


def serialize_withdrawal(
    withdrawal: Withdrawal, *, include_detail_fields: bool = False
) -> dict[str, object]:
    """Serialise a withdrawal for the creation response or the history listing."""
    data: dict[str, object] = {
        "id": str(withdrawal.id),
        "amount": withdrawal.amount,
        "currency": "IDR",
        "status": withdrawal.status,
        "provider_reference": withdrawal.provider_reference,
        "destination": {
            "bank_code": withdrawal.bank_code,
            "account_number": f"••••••{withdrawal.account_number_last4}",
            "account_holder_name": withdrawal.account_holder_name,
        },
        "requested_at": iso_utc(withdrawal.requested_at),
        "state_history": _withdrawal_state_history(withdrawal, include_actor=include_detail_fields),
    }
    if not include_detail_fields:
        return data

    is_failed = withdrawal.status == WithdrawalStatus.FAILED
    data["failure_reason"] = withdrawal.failure_reason if is_failed else None
    data["failure_detail"] = (withdrawal.failure_detail or None) if is_failed else None
    data["settled_at"] = iso_utc(withdrawal.settled_at)
    if withdrawal.status == WithdrawalStatus.UNKNOWN:
        unknown_audit = (
            AuditLog.objects.filter(
                object_type="withdrawal",
                object_id=withdrawal.id,
                action=AuditAction.PAYMENT_RECONCILIATION_REQUIRED,
            )
            .order_by("created_at")
            .first()
        )
        open_since = (
            unknown_audit.created_at if unknown_audit is not None else withdrawal.requested_at
        )
        data["reconciliation"] = {
            "open_since": iso_utc(open_since),
            "attempts": 0,
            "next_attempt_at": None,
        }
    else:
        data["reconciliation"] = None
    return data
