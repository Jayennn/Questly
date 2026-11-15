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

The destination is copied onto the withdrawal row rather than referenced from a
saved account, so a later edit to a saved account cannot rewrite where money
already went.
"""

import logging
import uuid
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

from django.conf import settings
from django.db import transaction as db_transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.models import AuditAction
from apps.users.enums import VerificationDecision, VerificationStatus
from apps.users.models import User, VerificationSubmission
from apps.wallet.enums import AccountType, EntryDirection, EventType, WithdrawalStatus
from apps.wallet.models import LedgerAccount, Withdrawal
from apps.wallet.services import xendit
from apps.wallet.services.ledger import (
    ZERO,
    Entry,
    account_for,
    balance_for,
    external_account,
    post,
)
from config.errors import ServiceError

logger = logging.getLogger(__name__)

MIN_AMOUNT = settings.WITHDRAWAL_MIN_AMOUNT
MAX_AMOUNT = settings.WITHDRAWAL_MAX_AMOUNT
FEE = settings.WITHDRAWAL_FEE

# Bank codes the platform will send to. A closed list rather than free text: a
# typo in a bank code is a payout that fails after the money has been reserved,
# and the failure surfaces as an unexplained "processing" row.
SUPPORTED_BANKS = frozenset(
    {
        "BCA",
        "BNI",
        "BRI",
        "MANDIRI",
        "PERMATA",
        "CIMB",
        "BSI",
        "DANAMON",
        "BTN",
        "OCBC",
        "PANIN",
        "MEGA",
    }
)


def _validated_amount(raw: Any) -> Decimal:
    """Parse a withdrawal amount, refusing anything not whole rupiah in bounds."""
    try:
        amount = Decimal(str(raw).strip())
    except (InvalidOperation, AttributeError, ValueError) as exc:
        raise ServiceError("The amount is not a number", 400) from exc

    if not amount.is_finite():
        raise ServiceError("The amount is not a number", 400)
    if amount != amount.to_integral_value():
        raise ServiceError("The amount must be whole rupiah", 400)
    if amount < MIN_AMOUNT:
        raise ServiceError(f"The minimum withdrawal is {MIN_AMOUNT:.0f}", 400)
    if amount > MAX_AMOUNT:
        raise ServiceError(f"The maximum withdrawal is {MAX_AMOUNT:.0f}", 400)
    return amount.quantize(Decimal("0.01"))


def _verified_legal_name(user: User) -> str:
    """The name on the account's approved identity submission.

    Read from the submission rather than from a field on `User` because the
    submission is where the reviewer recorded it, and a projection of it on the
    account would be a second place to keep in step.
    """
    if user.verification_status != VerificationStatus.VERIFIED:
        raise ServiceError(
            "Only verified accounts can withdraw. Submit a verification request first.",
            403,
        )

    submission = (
        VerificationSubmission.objects.filter(
            user=user, status=VerificationDecision.APPROVED
        )
        .order_by("-reviewed_at")
        .first()
    )
    if submission is None:
        # Verified without a submission — seeded, or set by hand. There is no
        # name to compare against, so the safe answer is to refuse rather than
        # to skip the check that makes withdrawals safe.
        raise ServiceError(
            "This account has no approved identity on file, so a withdrawal "
            "cannot be matched to a name",
            409,
        )
    return submission.legal_name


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


def request_withdrawal(user: User, data: Mapping[str, Any]) -> Withdrawal:
    """Reserve the funds, then ask the gateway to send them.

    The order is deliberate and the two halves are separate transactions. The
    reserve commits the money first, so a gateway call that hangs or crashes
    cannot leave a payout in flight for funds the user still holds. If the call
    fails, the reserve is reversed and the row is marked failed.
    """
    amount = _validated_amount(data.get("amount"))

    bank_code = str(data.get("bank_code") or "").strip().upper()
    if bank_code not in SUPPORTED_BANKS:
        raise ServiceError(
            "Unsupported bank",
            400,
            {"bank_code": [f"must be one of {sorted(SUPPORTED_BANKS)}"]},
        )

    account_number = str(data.get("account_number") or "").strip()
    if not (account_number.isdigit() and 6 <= len(account_number) <= 20):
        raise ServiceError(
            "The account number must be 6 to 20 digits",
            400,
            {"account_number": ["must be 6 to 20 digits"]},
        )

    holder = str(data.get("account_holder_name") or "").strip()
    if len(holder) < 3:
        raise ServiceError(
            "The account holder name is required",
            400,
            {"account_holder_name": ["must be at least 3 characters"]},
        )

    legal_name = _verified_legal_name(user)

    # Case and spacing only: the bank compares the string, and "BUDI  SANTOSO"
    # against "Budi Santoso" is a mismatch a person would call a match. Anything
    # looser than this starts accepting names that differ.
    if " ".join(holder.split()).casefold() != " ".join(legal_name.split()).casefold():
        raise ServiceError(
            "The account holder name must match your verified identity",
            403,
        )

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
        )

    external_id = f"withdrawal_{uuid.uuid4().hex}"

    with db_transaction.atomic():
        withdrawal = Withdrawal.objects.create(
            user=user,
            amount=amount,
            fee=fee,
            total_debited=total,
            bank_code=bank_code,
            account_number=account_number,
            account_holder_name=holder,
            status=WithdrawalStatus.PROCESSING,
            provider="xendit",
            # Placeholder until the gateway answers; both columns are unique and
            # the external id already is, so this cannot collide.
            provider_ref=external_id,
            external_id=external_id,
        )
        _reserve(withdrawal)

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
        return withdrawal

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
        # The reserve is undone rather than left sitting in clearing: a payout
        # that was never requested must not look like one that might still
        # arrive, and the user's money must be spendable again.
        with db_transaction.atomic():
            _reverse(withdrawal, settled=False)
            withdrawal.status = WithdrawalStatus.FAILED
            withdrawal.failure_code = "GATEWAY_UNAVAILABLE"
            withdrawal.save(update_fields=["status", "failure_code", "updated_at"])
        logger.error("Withdrawal %s could not be requested: %s", external_id, exc)
        raise ServiceError(
            "The payout could not be requested; nothing was deducted", 502
        ) from exc

    withdrawal.provider_ref = str(payout.get("payout_id") or payout["id"])
    withdrawal.save(update_fields=["provider_ref", "updated_at"])
    return withdrawal


def _locked(withdrawal_id: uuid.UUID) -> Withdrawal:
    withdrawal = Withdrawal.objects.select_for_update().filter(pk=withdrawal_id).first()
    if withdrawal is None:
        raise ServiceError("Withdrawal not found", 404)
    return withdrawal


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
        withdrawal.save(update_fields=["status", "settled_at", "updated_at"])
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
        return withdrawal


def find_for_callback(payload: Mapping[str, Any]) -> Withdrawal:
    """Locate the row a payout callback refers to."""
    data = payload.get("data")
    if not isinstance(data, Mapping):
        raise ServiceError("The callback carries no payout", 400)

    payout_id = data.get("payout_id") or data.get("id")
    reference_id = data.get("reference_id")

    withdrawal = None
    if payout_id:
        withdrawal = Withdrawal.objects.filter(provider_ref=str(payout_id)).first()
    if withdrawal is None and reference_id:
        withdrawal = Withdrawal.objects.filter(external_id=str(reference_id)).first()

    if withdrawal is None:
        raise ServiceError("Unknown withdrawal", 404)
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
    if status in (xendit.PAYOUT_FAILED, xendit.PAYOUT_REJECTED):
        return fail(withdrawal.id, code=str(data.get("failure_code", "")))

    # ACCEPTED and PENDING_COMPLIANCE both mean "still moving". Neither is
    # terminal, so the row stays `processing` and the sweep will catch it if the
    # next callback never arrives.
    return withdrawal


def read_withdrawal(user: User, withdrawal_id: uuid.UUID) -> Withdrawal:
    """One withdrawal, scoped to its owner.

    404 rather than 403 for someone else's row: whether an id exists is not
    something a stranger needs to learn.
    """
    withdrawal = Withdrawal.objects.filter(pk=withdrawal_id, user=user).first()
    if withdrawal is None:
        raise ServiceError("Withdrawal not found", 404)
    return withdrawal


def recent_withdrawals(user: User, limit: int = 10) -> list[Withdrawal]:
    return list(Withdrawal.objects.filter(user=user)[:limit])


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
        raise ServiceError("Simulated payouts are only available in test mode", 403)

    withdrawal = read_withdrawal(user, withdrawal_id)
    if withdrawal.status != WithdrawalStatus.PROCESSING:
        raise ServiceError("That withdrawal is no longer in flight", 409)

    if succeed:
        return settle(withdrawal.id)
    return fail(withdrawal.id, code="SIMULATED_FAILURE")
