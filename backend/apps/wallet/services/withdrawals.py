"""Withdrawals: money leaving the system.

Three postings, and the rule that makes them trustworthy is that **the reserve
happens before the gateway is asked**. A payout requested before the funds were
committed would let a user spend the same rupiah twice: once as a withdrawal and
once on a quest.

    reserve   available  -> clearing      (funds committed, payout requested)
    settle    clearing   -> external      (the bank credited the account)
    reversal  clearing   -> available     (the payout failed; money comes back)

A reversal after settlement debits `external` instead of `clearing`, because by
then the money has already left the system and the gateway has refunded it to the
platform's balance.

Two rules are not about the ledger and matter just as much:

- **The account must be verified.** An unverified account cannot send money out;
  this is the whole reason `verification_status` exists.
- **The destination name must match the verified legal name.** A payout to a name
  the platform has not verified is how money laundering looks from the outside.
  This is the strongest link in the chain, and it is only possible because
  verification stores the legal name rather than just a flag.

The destination comes from a saved `BankAccount`, chosen by id, and is **copied**
onto the withdrawal row. The saved account is the input; the copy is the record.
Deleting or editing the saved account therefore cannot rewrite where money
already went — which is the only reason it is safe to let users delete one.
"""

import logging
import uuid
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

from django.conf import settings
from django.db import IntegrityError
from django.db import transaction as db_transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.models import AuditAction
from apps.notifications.enums import NotificationType
from apps.notifications.services import notify
from apps.users.models import User
from apps.wallet.enums import (
    AccountType,
    EntryDirection,
    EventType,
    WithdrawalStatus,
)
from apps.wallet.models import LedgerAccount, Withdrawal
from apps.wallet.selectors.bank_account import get_user_bank_account
from apps.wallet.selectors.withdrawal import get_withdrawal
from apps.wallet.services import xendit
from apps.wallet.services.identity import names_match, verified_legal_name
from apps.wallet.services.ledger import (
    ZERO,
    Entry,
    account_for,
    balance_for,
    external_account,
    post,
)
from config.errors import ErrorCode, ServiceError

logger = logging.getLogger(__name__)

MIN_AMOUNT = settings.WITHDRAWAL_MIN_AMOUNT
MAX_AMOUNT = settings.WITHDRAWAL_MAX_AMOUNT
FEE = settings.WITHDRAWAL_FEE


def _validated_amount(raw: Any) -> Decimal:
    """Parse a withdrawal amount, refusing anything not whole rupiah in bounds."""
    try:
        amount = Decimal(str(raw).strip())
    except (InvalidOperation, AttributeError, ValueError) as exc:
        raise ServiceError(
            "The amount is not a number", 400, code=ErrorCode.AMOUNT_INVALID
        ) from exc

    if not amount.is_finite():
        raise ServiceError(
            "The amount is not a number", 400, code=ErrorCode.AMOUNT_INVALID
        )
    if amount != amount.to_integral_value():
        raise ServiceError(
            "The amount must be whole rupiah", 400, code=ErrorCode.AMOUNT_NOT_WHOLE
        )
    if amount < MIN_AMOUNT:
        raise ServiceError(
            f"The minimum withdrawal is {MIN_AMOUNT:.0f}",
            400,
            code=ErrorCode.WITHDRAWAL_BELOW_MINIMUM,
        )
    if amount > MAX_AMOUNT:
        raise ServiceError(
            f"The maximum withdrawal is {MAX_AMOUNT:.0f}",
            400,
            code=ErrorCode.WITHDRAWAL_ABOVE_MAXIMUM,
        )
    return amount.quantize(Decimal("0.01"))


def _clearing_account(withdrawal_id: uuid.UUID) -> LedgerAccount:
    """The clearing account for one withdrawal.

    Keyed by withdrawal rather than shared, for the same reason escrow is keyed by
    quest: the funds belong to a specific payout, so a reversal can only ever
    touch its own.
    """
    account, _ = LedgerAccount.objects.get_or_create(
        code=f"WITHDRAWAL_CLEARING:{withdrawal_id}",
        defaults={"account_type": AccountType.WITHDRAWAL_CLEARING},
    )
    return account


def _reserve(withdrawal: Withdrawal) -> None:
    """Commit the funds: out of available, into clearing, with the fee."""
    entries = [
        Entry(
            account=account_for(withdrawal.user),
            direction=EntryDirection.DEBIT,
            amount=withdrawal.total_debited,
        ),
        Entry(
            account=_clearing_account(withdrawal.id),
            direction=EntryDirection.CREDIT,
            amount=withdrawal.amount,
        ),
    ]
    if withdrawal.fee > ZERO:
        # The fee is platform revenue, so it leaves the user's balance and lands
        # on the commission account in the same transaction. Charging it in a
        # second posting would let a withdrawal happen without its fee.
        from apps.wallet.services.escrow import commission_account

        entries.append(
            Entry(
                account=commission_account(),
                direction=EntryDirection.CREDIT,
                amount=withdrawal.fee,
            )
        )

    audit.record(
        action=AuditAction.WITHDRAWAL_RESERVED,
        object_type="withdrawal",
        object_id=withdrawal.id,
        actor=withdrawal.user,
        metadata={
            "amount": str(withdrawal.amount),
            "fee": str(withdrawal.fee),
            "bank_code": withdrawal.bank_code,
        },
    )

    post(
        event_type=EventType.WITHDRAWAL_RESERVE,
        idempotency_key=f"withdrawal_reserve:{withdrawal.id}",
        reference_type="withdrawal",
        reference_id=withdrawal.id,
        entries=entries,
    )


def _reverse(withdrawal: Withdrawal, *, settled: bool) -> None:
    """Give the funds back, from whichever pot they are sitting in.

    `settled` distinguishes the two cases: a payout that never left debits
    clearing, one that left and bounced debits the external account the gateway
    refunded into. Both credit the user the full amount plus the fee, because a
    withdrawal that did not happen should cost nothing.
    """
    from apps.wallet.services.escrow import commission_account

    source = external_account() if settled else _clearing_account(withdrawal.id)

    entries = [
        Entry(
            account=source,
            direction=EntryDirection.DEBIT,
            amount=withdrawal.amount,
        ),
        Entry(
            account=account_for(withdrawal.user),
            direction=EntryDirection.CREDIT,
            amount=withdrawal.total_debited,
        ),
    ]
    if withdrawal.fee > ZERO:
        entries.append(
            Entry(
                account=commission_account(),
                direction=EntryDirection.DEBIT,
                amount=withdrawal.fee,
            )
        )

    post(
        event_type=EventType.WITHDRAWAL_REVERSAL,
        idempotency_key=f"withdrawal_reversal:{withdrawal.id}",
        reference_type="withdrawal",
        reference_id=withdrawal.id,
        entries=entries,
    )


def request_withdrawal(user: User, data: Mapping[str, Any]) -> tuple[Withdrawal, bool]:
    """Reserve the funds, then ask the gateway to send them.

    Returns `(withdrawal, created)`. `created` is False when this call found an
    identical withdrawal already in flight and returned it rather than starting a
    second one, so the view can answer 201 or 200 accordingly.

    The order is deliberate and the two halves are separate transactions. The
    reserve commits the money first, so a gateway call that hangs or crashes
    cannot leave a payout in flight for funds the user still holds.

    Three outcomes once the reserve is committed, and they are not the same:

    - **Confirmed success.** The gateway answered with a payout id, which is
      stored on the row. The row stays `processing` until a callback or the sweep
      reports the payout's fate.

    - **Definite refusal.** The gateway answered 4xx (other than a duplicate
      key): it rejected the request before acting on it, so no payout exists. The
      reserve is reversed, the fee goes back with it, and the row is `failed`.

    - **Ambiguous.** No answer, a 5xx, or a 409 for a key it already has. A
      payout may exist at the gateway while we hold no id for it. Reversing here
      would credit the user *and* pay the bank, which no later reconciliation can
      undo — so the reserve is **kept**, the row stays `processing` with
      `provider_ref` still holding the reference id, and it is returned as a
      success. The caller polls the same endpoint it would poll after a confirmed
      success. `reconcile_withdrawals` resolves the row by replaying the request
      under the same idempotency key, which the gateway answers with the original
      payout instead of sending a second one.

    The destination comes from a saved account, chosen by id, and is **copied**
    onto the withdrawal. The copy is what makes the record true later: the user
    may edit or delete that saved account, and the payout must still say where the
    money went.
    """
    amount = _validated_amount(data.get("amount"))

    account = get_user_bank_account(user, data.get("bank_account_id"))
    bank_code = account.bank_code
    account_number = account.account_number
    holder = account.account_holder_name

    # Checked again here, and not only when the account was saved: an identity can
    # be re-verified with a corrected name afterwards, and a saved account must
    # not keep routing money to the name that was superseded. This is the check
    # that stands between a stale row and a payout.
    legal_name = verified_legal_name(user)
    if not names_match(holder, legal_name):
        raise ServiceError(
            "The account holder name must match your verified identity",
            403,
            code=ErrorCode.BANK_ACCOUNT_HOLDER_MISMATCH,
        )

    # An identical withdrawal already in flight is this request, retried — the
    # client never learned whether the first one worked. Returning it is what
    # keeps a retry from minting a second payout.
    existing = _identical_in_flight(user, amount, bank_code, account_number)
    if existing is not None:
        return existing, False

    # Quantized like the amount: `Decimal("2500")` prints as `2500`, and a fee
    # that renders differently from the balance it is subtracted from reads as a
    # different number to anyone comparing them.
    fee = Decimal(str(FEE)).quantize(Decimal("0.01"))
    total = amount + fee

    available = balance_for(account_for(user)).available
    if available < total:
        raise ServiceError(
            f"Your available balance is {available}, which does not cover "
            f"{amount} plus a {fee} fee",
            402,
            code=ErrorCode.INSUFFICIENT_BALANCE,
        )

    external_id = f"withdrawal_{uuid.uuid4().hex}"

    try:
        with db_transaction.atomic():
            # Serialize this user's withdrawals on their available account row
            # and re-check the balance under the lock.
            #
            # The check above read the balance outside any transaction, so it
            # cannot be the one that decides: two concurrent requests would both
            # see enough, and `post` neither locks the account nor asserts that
            # it stays non-negative. Locking the account row makes the second
            # request wait for the first to commit and then see the reduced
            # balance, which is what turns "sufficient funds" from a check into
            # an invariant.
            locked = (
                LedgerAccount.objects.select_for_update()
                .filter(pk=account_for(user).pk)
                .first()
            )
            available = balance_for(locked).available if locked else ZERO
            if available < total:
                raise ServiceError(
                    f"Your available balance is {available}, which does not cover "
                    f"{amount} plus a {fee} fee",
                    402,
                    code=ErrorCode.INSUFFICIENT_BALANCE,
                )

            withdrawal = Withdrawal.objects.create(
                user=user,
                bank_account=account,
                amount=amount,
                fee=fee,
                total_debited=total,
                bank_code=bank_code,
                account_number=account_number,
                account_holder_name=holder,
                status=WithdrawalStatus.PROCESSING,
                provider="xendit",
                # The reference id doubles as the provider_ref until the gateway
                # answers. Both columns are unique, so this cannot collide, and
                # leaving it set is what lets a replay or a callback find the row
                # when the payout id was never learned.
                provider_ref=external_id,
                external_id=external_id,
            )
            _reserve(withdrawal)
    except IntegrityError:
        # The check above races: two concurrent retries both see no in-flight row
        # and both insert. The conditional unique constraint refuses the second,
        # and the loser returns the winner's row. The read happens *after* the
        # atomic block has exited, because a failed statement marks the
        # transaction broken and any further query inside it would fail too.
        existing = _identical_in_flight(user, amount, bank_code, account_number)
        if existing is None:
            # The constraint fired but the row is not there: the duplicate was
            # not an in-flight withdrawal, so something else went wrong.
            raise
        return existing, False

    if settings.XENDIT_MODE != "live":
        # Test mode stops after the reserve. The sandbox account has no domestic
        # bank payout channel — `POST /v3/payouts` answers "No identifiers were
        # matching for the provided channel" — so a gateway call here would only
        # ever fail, and a failed row is one the simulator cannot finish. The row
        # stays `processing` and `POST .../simulate/` completes it through the
        # same settle and reversal a callback uses.
        #
        # The consequence is honest and worth naming: test mode does not exercise
        # `create_payout`. That adapter is covered by unit tests and by going
        # live, the same way the QRIS placeholder is.
        return withdrawal, True

    try:
        payout = xendit.create_payout(
            reference_id=external_id,
            amount=amount,
            bank_code=bank_code,
            account_number=account_number,
            account_holder_name=holder,
            description=f"Questly withdrawal {external_id}",
        )
    except ServiceError as exc:
        if xendit.outcome_is_unknown(exc):
            # A payout may exist under this reference. Keep the reserve and the
            # row in flight; reconciliation replays the request to find out.
            logger.error(
                "Withdrawal %s has an unknown provider outcome (status=%s code=%s): %s",
                external_id,
                exc.provider_status,
                exc.provider_error_code or "-",
                exc,
            )
            withdrawal.failure_code = "GATEWAY_UNCONFIRMED"
            withdrawal.save(update_fields=["failure_code", "updated_at"])
            return withdrawal, True

        # The gateway refused it before acting, so no payout exists and the money
        # must be spendable again.
        with db_transaction.atomic():
            _reverse(withdrawal, settled=False)
            withdrawal.status = WithdrawalStatus.FAILED
            withdrawal.failure_code = "GATEWAY_UNAVAILABLE"
            withdrawal.save(update_fields=["status", "failure_code", "updated_at"])
        logger.error("Withdrawal %s was refused: %s", external_id, exc)
        raise ServiceError(
            "The payout could not be requested; nothing was deducted",
            502,
            code=ErrorCode.PAYOUT_REQUEST_FAILED,
        ) from exc

    withdrawal.provider_ref = str(payout.get("payout_id") or payout["id"])
    withdrawal.save(update_fields=["provider_ref", "updated_at"])
    return withdrawal, True


def _identical_in_flight(
    user: User,
    amount: Decimal,
    bank_code: str,
    account_number: str,
) -> Withdrawal | None:
    """The caller's in-flight withdrawal for exactly this request, if any.

    Matches on the four fields the conditional unique constraint covers, so this
    and the database agree on what "identical" means.
    """
    return Withdrawal.objects.filter(
        user=user,
        amount=amount,
        bank_code=bank_code,
        account_number=account_number,
        status=WithdrawalStatus.PROCESSING,
    ).first()


def _locked(withdrawal_id: uuid.UUID) -> Withdrawal:
    withdrawal = Withdrawal.objects.select_for_update().filter(pk=withdrawal_id).first()
    if withdrawal is None:
        raise ServiceError(
            "Withdrawal not found", 404, code=ErrorCode.WITHDRAWAL_NOT_FOUND
        )
    return withdrawal


def _post_settle(withdrawal: Withdrawal) -> None:
    """The posting that moves reserved funds out of the system.

    Shared by the callback path and the admin reconciliation, because they are one
    money movement with two triggers — the same rule `_release_and_pay` follows for
    quest payouts. A second implementation is how the two would come to post
    different entries for the same event.
    """
    post(
        event_type=EventType.WITHDRAWAL_SETTLE,
        idempotency_key=f"withdrawal_settle:{withdrawal.id}",
        reference_type="withdrawal",
        reference_id=withdrawal.id,
        entries=[
            Entry(
                account=_clearing_account(withdrawal.id),
                direction=EntryDirection.DEBIT,
                amount=withdrawal.amount,
            ),
            Entry(
                account=external_account(),
                direction=EntryDirection.CREDIT,
                amount=withdrawal.amount,
            ),
        ],
    )


def settle(withdrawal_id: uuid.UUID) -> Withdrawal:
    """The bank credited the account: the money has left the system.

    Idempotent: a second `succeeded` callback for the same payout returns the row
    unchanged, because the settle posting's idempotency key would refuse to post
    twice anyway and reporting success is more useful than an error.
    """
    with db_transaction.atomic():
        withdrawal = _locked(withdrawal_id)

        if withdrawal.status == WithdrawalStatus.SUCCEEDED:
            return withdrawal
        if withdrawal.status in (
            WithdrawalStatus.FAILED,
            WithdrawalStatus.REVERSED,
        ):
            # A `succeeded` arriving after a failure is a stale retry, not a
            # second payment. Honouring it would mark money as gone that has
            # already been given back.
            logger.warning(
                "Ignoring SUCCEEDED for withdrawal %s in state %s",
                withdrawal.external_id,
                withdrawal.status,
            )
            return withdrawal

        _post_settle(withdrawal)

        audit.record(
            action=AuditAction.WITHDRAWAL_SETTLED,
            object_type="withdrawal",
            object_id=withdrawal.id,
            actor_label="system",
            metadata={
                "amount": str(withdrawal.amount),
                "provider_ref": withdrawal.provider_ref,
            },
        )

        withdrawal.status = WithdrawalStatus.SUCCEEDED
        withdrawal.settled_at = timezone.now()
        # A row that was in flight with an unknown provider outcome carries
        # `GATEWAY_UNCONFIRMED`, and a failed-then-settled row carries whatever
        # the refusal was. Once the money has left, neither describes the row any
        # more, and the serializer would report it on a succeeded withdrawal.
        withdrawal.failure_code = ""
        withdrawal.save(
            update_fields=["status", "settled_at", "failure_code", "updated_at"]
        )

        # FR-011: an asynchronous payout has no other way to reach its owner.
        # `unknown` sends nothing (§7.5), which is why this sits on the terminal
        # branch only.
        notify(
            recipient=withdrawal.user,
            type=NotificationType.WITHDRAWAL_SETTLED,
            payload={
                "withdrawal_id": withdrawal.id,
                "amount": int(withdrawal.amount),
            },
        )
        return withdrawal


def fail(
    withdrawal_id: uuid.UUID,
    *,
    code: str = "",
    reversed_after_settlement: bool = False,
) -> Withdrawal:
    """The payout did not happen: give the money back.

    Two shapes, one function, because they differ only in which pot the funds come
    out of. `reversed_after_settlement` is the bounceback case — the bank credited
    and then pulled the money back, so it comes out of the external account.
    """
    with db_transaction.atomic():
        withdrawal = _locked(withdrawal_id)

        if withdrawal.status in (
            WithdrawalStatus.FAILED,
            WithdrawalStatus.REVERSED,
        ):
            return withdrawal
        if (
            withdrawal.status == WithdrawalStatus.SUCCEEDED
            and not reversed_after_settlement
        ):
            # A plain failure arriving after success is a stale retry. Reversing
            # it would credit money that already reached the bank.
            logger.warning(
                "Ignoring FAILED for withdrawal %s after it succeeded",
                withdrawal.external_id,
            )
            return withdrawal

        _reverse(withdrawal, settled=reversed_after_settlement)

        audit.record(
            action=AuditAction.WITHDRAWAL_FAILED,
            object_type="withdrawal",
            object_id=withdrawal.id,
            actor_label="system",
            metadata={
                "amount": str(withdrawal.amount),
                "failure_code": code[:64],
                "reversed_after_settlement": reversed_after_settlement,
            },
        )

        withdrawal.status = (
            WithdrawalStatus.REVERSED
            if reversed_after_settlement
            else WithdrawalStatus.FAILED
        )
        withdrawal.failure_code = code[:64]
        withdrawal.save(update_fields=["status", "failure_code", "updated_at"])

        notify(
            recipient=withdrawal.user,
            type=NotificationType.WITHDRAWAL_FAILED,
            payload={
                "withdrawal_id": withdrawal.id,
                "amount": int(withdrawal.amount),
                "failure_reason": withdrawal.failure_code,
            },
        )
        return withdrawal


def find_for_callback(payload: Mapping[str, Any]) -> Withdrawal:
    """Locate the row a payout callback refers to."""
    data = payload.get("data")
    if not isinstance(data, Mapping):
        raise ServiceError(
            "The callback carries no payout",
            400,
            code=ErrorCode.WEBHOOK_PAYLOAD_INVALID,
        )

    payout_id = data.get("payout_id") or data.get("id")
    reference_id = data.get("reference_id")

    withdrawal = None
    if payout_id:
        withdrawal = Withdrawal.objects.filter(provider_ref=str(payout_id)).first()
    if withdrawal is None and reference_id:
        withdrawal = Withdrawal.objects.filter(external_id=str(reference_id)).first()

    if withdrawal is None:
        raise ServiceError(
            "Unknown withdrawal", 404, code=ErrorCode.WITHDRAWAL_NOT_FOUND
        )
    return withdrawal


def apply_callback(payload: Mapping[str, Any]) -> Withdrawal:
    """Route one verified payout callback to the operation it describes."""
    withdrawal = find_for_callback(payload)
    data = payload.get("data") or {}
    status = xendit.payout_status(payload)

    logger.info(
        "Xendit payout callback for %s: %s", withdrawal.external_id, dict(payload)
    )

    if status == xendit.PAYOUT_SUCCEEDED:
        return settle(withdrawal.id)
    if status == xendit.PAYOUT_REVERSED:
        return fail(
            withdrawal.id,
            code=str(data.get("failure_code", "")),
            reversed_after_settlement=True,
        )
    if status in xendit.PAYOUT_TERMINAL_FAILURES:
        # FAILED, REJECTED, CANCELLED and EXPIRED all mean the same thing to us:
        # no money will ever leave, so the reserve goes back. `CANCELLED` and
        # `EXPIRED` used to fall through to "still moving", which left the funds
        # in clearing forever — the sweep only re-reads PROCESSING rows, so it
        # kept asking and kept being told the same terminal answer.
        return fail(withdrawal.id, code=str(data.get("failure_code", "")) or status)

    # ACCEPTED, PENDING_COMPLIANCE_ASSESSMENT, ROUTING, REQUESTED, READY and
    # LOCKED all mean "still moving". None is terminal, so the row stays
    # `processing` and the sweep catches it if the next callback never arrives.
    return withdrawal


# The two outcomes an operator may record. Deliberately not the full
# `WithdrawalStatus` set: `processing` is what a reconciliation resolves, and a
# `reversed` is a `failed` that the bank had already credited — an accounting
# distinction the operator does not choose, because the callback that reports it
# does.
RECONCILE_SUCCEEDED = WithdrawalStatus.SUCCEEDED
RECONCILE_FAILED = WithdrawalStatus.FAILED

MIN_RECONCILIATION_REASON = 10
MAX_RECONCILIATION_REASON = 500
MAX_RECONCILIATION_REFERENCE = 128


def reconcile_withdrawal(
    admin: User,
    withdrawal_id: uuid.UUID,
    data: Mapping[str, Any],
) -> Withdrawal:
    """E-66: an Admin resolves a payout the gateway never answered.

    The operator supplies the evidence the platform could not obtain itself: what
    the gateway's dashboard says happened, the reference that shows it, and why
    they concluded so. Nothing here infers an outcome — a reconciliation that
    guessed would be a money movement with no evidence behind it, which is the
    one thing this endpoint exists to prevent.

    **Terminal rows are refused, not re-resolved.** `processing` is the only
    status this accepts. A row already `succeeded` or `failed`/`reversed` has had
    its funds moved, and resolving it again is either a double refund or a
    settlement of money that was given back — so it answers `409` with
    `WITHDRAWAL_ALREADY_RESOLVED` rather than quietly returning the row.

    **Locking.** The withdrawal row is locked first, then the owner's available
    ledger account when the outcome refunds. That order is the same one
    `request_withdrawal` takes, so a reconciliation and a concurrent withdrawal
    request serialize instead of deadlocking, and the balance is re-read under the
    lock rather than trusted from before it.

    **Idempotency.** The postings reuse the keys the callback path uses
    (`withdrawal_settle:{id}`, `withdrawal_reversal:{id}`), so the ledger refuses a
    second posting of the same event even if two paths raced. The status guard
    above is the first line; the ledger key is the backstop.

    **Late callbacks.** `settle()` and `fail()` already ignore a terminal row, so
    a webhook that arrives after this decision cannot double-apply. The one case
    that still moves money is a `REVERSED` callback — the bank credited and then
    pulled the money back — which is a real event and must reverse, whichever path
    decided the row.
    """
    outcome = str(data.get("outcome") or "").strip().lower()
    reference = str(data.get("provider_reference") or "").strip()
    reason = str(data.get("reason") or "").strip()

    errors: dict[str, list[str]] = {}
    if outcome not in (RECONCILE_SUCCEEDED, RECONCILE_FAILED):
        errors["outcome"] = [
            f"must be one of ['{RECONCILE_SUCCEEDED}', '{RECONCILE_FAILED}']"
        ]
    if not reference:
        errors["provider_reference"] = [
            "is required: the gateway reference the decision was read from"
        ]
    elif len(reference) > MAX_RECONCILIATION_REFERENCE:
        errors["provider_reference"] = [
            f"must be at most {MAX_RECONCILIATION_REFERENCE} characters"
        ]
    if len(reason) < MIN_RECONCILIATION_REASON:
        errors["reason"] = [
            f"must be {MIN_RECONCILIATION_REASON} to "
            f"{MAX_RECONCILIATION_REASON} characters: this is the evidence note "
            "the audit trail keeps"
        ]
    elif len(reason) > MAX_RECONCILIATION_REASON:
        errors["reason"] = [f"must be at most {MAX_RECONCILIATION_REASON} characters"]

    if errors:
        raise ServiceError(
            "Reconciliation invalid",
            400,
            errors,
            code=ErrorCode.WITHDRAWAL_RECONCILIATION_INVALID,
        )

    with db_transaction.atomic():
        withdrawal = _locked(withdrawal_id)

        if withdrawal.status != WithdrawalStatus.PROCESSING:
            raise ServiceError(
                "That withdrawal has already been resolved",
                409,
                code=ErrorCode.WITHDRAWAL_ALREADY_RESOLVED,
            )

        previous = withdrawal.status
        now = timezone.now()

        if outcome == RECONCILE_SUCCEEDED:
            # The money left the system: clearing -> external. No balance change
            # for the user, because the reserve already debited them.
            _post_settle(withdrawal)
            withdrawal.status = WithdrawalStatus.SUCCEEDED
            withdrawal.settled_at = now
            withdrawal.failure_code = ""
        else:
            # Serialize the refund on the owner's available account, so a
            # concurrent withdrawal request sees the restored balance rather than
            # the one from before this credit.
            LedgerAccount.objects.select_for_update().filter(
                pk=account_for(withdrawal.user).pk
            ).first()
            _reverse(withdrawal, settled=False)
            withdrawal.status = WithdrawalStatus.FAILED
            withdrawal.failure_code = "RECONCILED_FAILED"

        withdrawal.reconciled_by = admin
        withdrawal.reconciled_at = now
        withdrawal.reconciliation_reference = reference[:MAX_RECONCILIATION_REFERENCE]
        withdrawal.reconciliation_note = reason[:MAX_RECONCILIATION_REASON]
        withdrawal.save(
            update_fields=[
                "status",
                "settled_at",
                "failure_code",
                "reconciled_by",
                "reconciled_at",
                "reconciliation_reference",
                "reconciliation_note",
                "updated_at",
            ]
        )

        audit.record(
            action=AuditAction.WITHDRAWAL_RECONCILED,
            object_type="withdrawal",
            object_id=withdrawal.id,
            actor=admin,
            metadata={
                "previous_status": previous,
                "new_status": withdrawal.status,
                "amount": str(withdrawal.amount),
                # The operator's evidence, and never the destination: the account
                # number is a bank detail, and a log line is a copy of it.
                "provider_reference": withdrawal.reconciliation_reference,
                "reason": withdrawal.reconciliation_note,
            },
        )

        # E-66 is the second emitter of the terminal pair (§16.2): a decision
        # made by hand reaches the owner the same way a callback's does.
        if withdrawal.status == WithdrawalStatus.SUCCEEDED:
            notify(
                recipient=withdrawal.user,
                type=NotificationType.WITHDRAWAL_SETTLED,
                payload={
                    "withdrawal_id": withdrawal.id,
                    "amount": int(withdrawal.amount),
                },
            )
        else:
            notify(
                recipient=withdrawal.user,
                type=NotificationType.WITHDRAWAL_FAILED,
                payload={
                    "withdrawal_id": withdrawal.id,
                    "amount": int(withdrawal.amount),
                    "failure_reason": withdrawal.failure_code,
                },
            )

        return withdrawal


def simulate_payout(
    user: User, withdrawal_id: uuid.UUID, *, succeed: bool
) -> Withdrawal:
    """Finish a withdrawal without a real payout. Sandbox only.

    Exists because the sandbox account has no domestic bank payout channel
    enabled: `create_payout` is refused with "No identifiers were matching for
    the provided channel", so without this the flow cannot be exercised before
    going live. Same shape as the top-up simulator, and the same guards.

    It does not call the gateway. It moves the row to the state the gateway would
    report and posts the matching ledger transaction, which is exactly what a
    callback does — so the code under test is the real code.
    """
    if settings.XENDIT_MODE != "test":
        raise ServiceError(
            "Simulated payouts are only available in test mode",
            403,
            code=ErrorCode.SIMULATION_DISABLED,
        )

    withdrawal = get_withdrawal(user, withdrawal_id)
    if withdrawal.status != WithdrawalStatus.PROCESSING:
        raise ServiceError(
            "That withdrawal is no longer in flight",
            409,
            code=ErrorCode.WITHDRAWAL_NOT_IN_FLIGHT,
        )

    if succeed:
        return settle(withdrawal.id)
    return fail(withdrawal.id, code="SIMULATED_FAILURE")
