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
import uuid
from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from django.conf import settings
from django.db import transaction as db_transaction
from django.utils import timezone

from apps.users.models import User
from apps.wallet.enums import TopUpStatus
from apps.wallet.models import TopUp
from apps.wallet.services import xendit
from apps.wallet.services.ledger import ZERO, credit
from config.errors import ServiceError

logger = logging.getLogger(__name__)

# A top-up is bounded so that a mistyped amount is refused before an invoice
# exists. The gateway has its own limits; these are the product's.
MIN_AMOUNT = settings.TOP_UP_MIN_AMOUNT
MAX_AMOUNT = settings.TOP_UP_MAX_AMOUNT


def _validated_amount(raw: Any) -> Decimal:
    """Parse an amount, refusing anything that is not whole rupiah in bounds.

    Whole rupiah because the currency has no subunit in practice, and because a
    client sending `50000.5` is a bug worth surfacing rather than rounding away.
    """
    try:
        amount = Decimal(str(raw).strip())
    except (InvalidOperation, AttributeError, ValueError) as exc:
        raise ServiceError("The amount is not a number", 400) from exc

    if not amount.is_finite():
        raise ServiceError("The amount is not a number", 400)
    if amount != amount.to_integral_value():
        raise ServiceError("The amount must be whole rupiah", 400)
    if amount <= ZERO:
        raise ServiceError("The amount must be greater than zero", 400)
    if amount < MIN_AMOUNT:
        raise ServiceError(f"The minimum top-up is {MIN_AMOUNT:.0f}", 400)
    if amount > MAX_AMOUNT:
        raise ServiceError(f"The maximum top-up is {MAX_AMOUNT:.0f}", 400)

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
    """Open a payable invoice and record the attempt.

    The row is written before the gateway is called, so a crash between the two
    leaves a `pending` row rather than an invoice nobody knows about. If the call
    fails the row is marked `failed`: a top-up that never existed must not sit in
    the statement looking like one that might still arrive.
    """
    amount = _validated_amount(raw_amount)
    external_id = f"topup_{uuid.uuid4().hex}"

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
        invoice = xendit.create_invoice(
            external_id=external_id,
            amount=amount,
            description=f"Questly top-up {external_id}",
            payer_email=user.email,
        )
    except ServiceError:
        top_up.status = TopUpStatus.FAILED
        top_up.save(update_fields=["status", "updated_at"])
        raise

    top_up.provider_ref = str(invoice["id"])
    top_up.checkout_url = str(invoice["invoice_url"])
    top_up.expires_at = _parse_time(invoice.get("expiry_date"))
    top_up.save(
        update_fields=[
            "provider_ref",
            "checkout_url",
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
    an expired invoice, but if it did the money arrived, and refusing to credit it
    would keep a user's money with nothing to show for it. A `failed` row is
    refused: no invoice was ever created, so a callback naming one is either a
    mistake or an attack.
    """
    with db_transaction.atomic():
        top_up = _locked(top_up_id)

        if top_up.status == TopUpStatus.PAID:
            return top_up
        if top_up.status == TopUpStatus.FAILED:
            raise ServiceError("That top-up has no invoice to settle", 409)

        amount = Decimal(str(paid_amount))
        if amount <= ZERO:
            raise ServiceError("The settled amount must be greater than zero", 400)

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

    Matched on the gateway's invoice id first and our external id second: the two
    are the same payment seen from either side, and matching both means a
    callback is found even if it arrives from a path that echoes only one.
    """
    invoice_id = payload.get("id")
    external_id = payload.get("external_id")

    top_up = None
    if invoice_id:
        top_up = TopUp.objects.filter(provider_ref=str(invoice_id)).first()
    if top_up is None and external_id:
        top_up = TopUp.objects.filter(external_id=str(external_id)).first()

    if top_up is None:
        # Not a client error: the gateway sent something we have no record of.
        raise ServiceError("Unknown top-up", 404)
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

    if status == xendit.PAID:
        return settle(
            top_up.id,
            paid_amount=payload.get("paid_amount") or payload.get("amount"),
            paid_at=payload.get("paid_at"),
            payment_method=str(payload.get("payment_method", "")),
            payment_channel=str(payload.get("payment_channel", "")),
        )
    if status == xendit.EXPIRED:
        return expire(top_up.id)
    return top_up


def read_top_up(user: User, top_up_id: uuid.UUID) -> TopUp:
    """One top-up, scoped to its owner.

    404 rather than 403 for someone else's row: whether an id exists is not
    something a stranger needs to learn.
    """
    top_up = TopUp.objects.filter(pk=top_up_id, user=user).first()
    if top_up is None:
        raise ServiceError("Top-up not found", 404)
    return top_up


def recent_top_ups(user: User, limit: int = 10) -> list[TopUp]:
    return list(TopUp.objects.filter(user=user)[:limit])
