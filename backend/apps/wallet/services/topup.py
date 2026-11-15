"""Top-ups: money coming in from outside the system.

The rule the whole module exists to enforce is that **a wallet is credited when
the gateway says the money settled, never when the client asks**. A client that
could credit itself would not need a payment gateway at all, so `create_top_up`
only ever records an intention and the callback is the only path that calls
`credit`.

That split is why there are two functions rather than one: the first is
reachable by any authenticated user, the second only by whoever holds the webhook
token.

Provider-agnostic on purpose. `create_top_up` knows about invoices and callbacks
in the abstract; `apps.wallet.services.xendit` is the only place that knows whose
API that is.
"""

import logging
import time
import uuid
from collections.abc import Mapping
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from django.conf import settings
from django.db import transaction as db_transaction
from django.utils import timezone

from apps.users.models import User
from apps.wallet.enums import TopUpStatus
from apps.wallet.models import TopUp
from apps.wallet.selectors.topup import get_top_up
from apps.wallet.services import xendit
from apps.wallet.services.ledger import ZERO, credit
from config.errors import ErrorCode, ServiceError

logger = logging.getLogger(__name__)

# A top-up is bounded so that a mistyped amount is refused before an invoice
# exists. The gateway has its own limits; these are the product's.
MIN_AMOUNT = settings.TOP_UP_MIN_AMOUNT
MAX_AMOUNT = settings.TOP_UP_MAX_AMOUNT

# How long a simulated payment is given to settle before the caller is told it is
# still pending. The gateway settled in about a second in practice; this is slack,
# not an expectation.
SIMULATE_POLL_ATTEMPTS = 6
SIMULATE_POLL_SECONDS = 0.5


def _validated_amount(raw: Any) -> Decimal:
    """Parse an amount, refusing anything that is not whole rupiah in bounds.

    Whole rupiah because the currency has no subunit in practice, and because a
    client sending `50000.5` is a bug worth surfacing rather than rounding away.
    """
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
    if amount <= ZERO:
        raise ServiceError(
            "The amount must be greater than zero",
            400,
            code=ErrorCode.AMOUNT_MUST_BE_POSITIVE,
        )
    if amount < MIN_AMOUNT:
        raise ServiceError(
            f"The minimum top-up is {MIN_AMOUNT:.0f}",
            400,
            code=ErrorCode.TOP_UP_BELOW_MINIMUM,
        )
    if amount > MAX_AMOUNT:
        raise ServiceError(
            f"The maximum top-up is {MAX_AMOUNT:.0f}",
            400,
            code=ErrorCode.TOP_UP_ABOVE_MAXIMUM,
        )

    # Stored at the ledger's scale, so the row and the balance agree to the
    # decimal place a client reads back.
    return amount.quantize(Decimal("0.01"))


def _parse_time(value: Any) -> datetime | None:
    """Parse an ISO 8601 timestamp from the gateway, or give up quietly.

    A timestamp is decoration on the row, not money: an unparseable one should
    not fail a top-up that otherwise succeeded.
    """
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if timezone.is_aware(parsed) else timezone.make_aware(parsed)


def create_top_up(user: User, raw_amount: Any) -> TopUp:
    """Ask the gateway for a payable QRIS code and record the attempt.

    The row is written before the gateway is called, so a crash between the two
    leaves a `pending` row rather than a code nobody knows about. If the call
    fails the row is marked `failed`: a top-up that never existed must not sit in
    the statement looking like one that might still arrive.
    """
    amount = _validated_amount(raw_amount)
    external_id = f"topup_{uuid.uuid4().hex}"
    expires_at = timezone.now() + timedelta(seconds=settings.XENDIT_INVOICE_TTL_SECONDS)

    top_up = TopUp.objects.create(
        user=user,
        amount=amount,
        status=TopUpStatus.PENDING,
        provider="xendit",
        # Placeholder until the gateway answers. Both columns are unique, and the
        # external id already is, so this cannot collide.
        provider_ref=external_id,
        external_id=external_id,
    )

    try:
        request = xendit.create_qris_payment(
            reference_id=external_id,
            amount=amount,
            # Zulu, seconds precision: the format Xendit documents.
            expires_at=expires_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            description=f"Questly top-up {external_id}",
        )
    except ServiceError:
        top_up.status = TopUpStatus.FAILED
        top_up.save(update_fields=["status", "updated_at"])
        raise

    top_up.provider_ref = str(request["payment_request_id"])
    top_up.qr_string = xendit.qr_string_from(request)
    top_up.channel_code = str(request.get("channel_code", xendit.CHANNEL_QRIS))
    top_up.expires_at = (
        _parse_time((request.get("channel_properties") or {}).get("expires_at"))
        or expires_at
    )
    top_up.save(
        update_fields=[
            "provider_ref",
            "qr_string",
            "channel_code",
            "expires_at",
            "updated_at",
        ]
    )
    return top_up


def _locked(top_up_id: uuid.UUID) -> TopUp:
    return TopUp.objects.select_for_update().get(pk=top_up_id)


def settle(
    top_up_id: uuid.UUID,
    *,
    paid_amount: Any,
    paid_at: Any = None,
    payment_method: str = "",
    payment_channel: str = "",
) -> TopUp:
    """Credit the wallet for a top-up the gateway reports as paid.

    Idempotent in two independent ways, because callbacks repeat: the row is
    locked and checked for `paid` before anything is posted, and the credit's
    idempotency key is the invoice id, so even a caller that skipped the check
    could not post twice.

    An `expired` row is still settled. The gateway should not accept a payment on
    an expired code, but if it did the money arrived, and refusing to credit it
    would keep a user's money with nothing to show for it. A `failed` row is
    refused: no code was ever issued, so a callback naming one is either a mistake
    or an attack.
    """
    with db_transaction.atomic():
        top_up = _locked(top_up_id)

        if top_up.status == TopUpStatus.PAID:
            return top_up
        if top_up.status == TopUpStatus.FAILED:
            raise ServiceError(
                "That top-up has no invoice to settle",
                409,
                code=ErrorCode.TOP_UP_NOT_PAYABLE,
            )

        amount = Decimal(str(paid_amount))
        if amount <= ZERO:
            raise ServiceError(
                "The settled amount must be greater than zero",
                400,
                code=ErrorCode.AMOUNT_MUST_BE_POSITIVE,
            )

        credit(
            top_up.user,
            amount,
            # The invoice id, not the request: the same payment delivered twice is
            # one credit, and a different payment is a different key.
            idempotency_key=f"top_up:{top_up.provider_ref}",
            reference_type="top_up",
            reference_id=top_up.id,
        )

        top_up.status = TopUpStatus.PAID
        top_up.paid_amount = amount
        top_up.paid_at = _parse_time(paid_at) or timezone.now()
        top_up.payment_method = payment_method
        top_up.payment_channel = payment_channel
        top_up.save(
            update_fields=[
                "status",
                "paid_amount",
                "paid_at",
                "payment_method",
                "payment_channel",
                "updated_at",
            ]
        )
        return top_up


def expire(top_up_id: uuid.UUID) -> TopUp:
    """Close a top-up that can no longer be paid.

    `paid` is never overwritten: a late expiry callback for a top-up that already
    settled is stale, and honouring it would hide a real credit behind an expired
    label.
    """
    with db_transaction.atomic():
        top_up = _locked(top_up_id)
        if top_up.status == TopUpStatus.PAID:
            return top_up
        if top_up.status == TopUpStatus.PENDING:
            top_up.status = TopUpStatus.EXPIRED
            top_up.save(update_fields=["status", "updated_at"])
        return top_up


def find_for_callback(payload: Mapping[str, Any]) -> TopUp:
    """Locate the row a callback refers to.

    Matched on the gateway's payment request id first and our reference id
    second: the two are the same payment seen from either side, and matching both
    means a callback is found even if it arrives from a path that echoes only one.
    """
    data = payload.get("data")
    if not isinstance(data, Mapping):
        raise ServiceError(
            "The callback carries no payment",
            400,
            code=ErrorCode.WEBHOOK_PAYLOAD_INVALID,
        )

    request_id = data.get("payment_request_id")
    reference_id = data.get("reference_id")

    top_up = None
    if request_id:
        top_up = TopUp.objects.filter(provider_ref=str(request_id)).first()
    if top_up is None and reference_id:
        top_up = TopUp.objects.filter(external_id=str(reference_id)).first()

    if top_up is None:
        # Not a client error: the gateway sent something we have no record of.
        raise ServiceError("Unknown top-up", 404, code=ErrorCode.TOP_UP_NOT_FOUND)
    return top_up


def apply_callback(payload: Mapping[str, Any]) -> TopUp:
    """Route one verified callback to the operation it describes.

    Unknown statuses are ignored rather than refused: the gateway may add one,
    and answering 2xx to something we do not act on is better than triggering six
    retries of a message we will never understand.
    """
    top_up = find_for_callback(payload)
    status = xendit.callback_status(payload)

    # The raw payload, so a field the gateway renames is visible in the log
    # rather than as a balance that quietly stopped moving. No token here: the
    # token arrives in a header and is never part of the body.
    logger.info("Xendit callback for %s: %s", top_up.external_id, dict(payload))

    data = payload.get("data") or {}

    if status == xendit.SUCCEEDED:
        # What captured, not what was requested: the two can differ and the
        # wallet must hold what actually arrived.
        captures = data.get("captures") or []
        capture = captures[0] if captures else {}
        return settle(
            top_up.id,
            paid_amount=(
                capture.get("capture_amount")
                or data.get("request_amount")
                or top_up.amount
            ),
            paid_at=capture.get("capture_timestamp") or data.get("updated"),
            payment_method=str(data.get("type", "")),
            payment_channel=str(data.get("channel_code", "")),
        )
    if status in (xendit.EXPIRED, xendit.FAILED):
        return expire(top_up.id)
    return top_up


def simulate_payment(user: User, top_up_id: uuid.UUID) -> TopUp:
    """Mark a top-up paid without money moving. Sandbox only.

    Exists because the sandbox returns a placeholder QR string: the code cannot be
    scanned, so without this the demo loop has no way to reach `paid` and nobody
    can exercise the credit path end to end before going live.

    Three guards, because this is the one path that can create money from
    nothing: the mode must be `test`, the row must be the caller's, and it must
    still be pending.
    """
    top_up = get_top_up(user, top_up_id)
    if top_up.status != TopUpStatus.PENDING:
        raise ServiceError(
            "That top-up is no longer payable", 409, code=ErrorCode.TOP_UP_NOT_PAYABLE
        )

    xendit.simulate_payment(top_up.provider_ref, top_up.amount)

    # The gateway accepts the simulation and settles it a moment later, so ask
    # until it answers. Without this the demo needs someone to run
    # `reconcile_top_ups` between the tap and the balance, which is not a
    # transaction a person can make.
    #
    # Bounded rather than indefinite: a simulation that has not settled within a
    # few seconds is one the sweep will catch, and holding the request open
    # longer only makes the button feel broken.
    for attempt in range(SIMULATE_POLL_ATTEMPTS):
        if attempt:
            time.sleep(SIMULATE_POLL_SECONDS)
        request = xendit.fetch_payment_request(top_up.provider_ref)
        if str(request.get("status", "")).upper() == xendit.SUCCEEDED:
            captures = request.get("captures") or []
            capture = captures[0] if captures else {}
            return settle(
                top_up.id,
                paid_amount=(
                    capture.get("capture_amount")
                    or request.get("request_amount")
                    or top_up.amount
                ),
                paid_at=capture.get("capture_timestamp") or request.get("updated"),
                payment_method=str(request.get("type", "")),
                payment_channel=str(request.get("channel_code", "")),
            )

    # Still settling. The row stays pending and the sweep finishes the job.
    return top_up
