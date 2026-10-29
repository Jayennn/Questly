"""Payment callbacks for top-up and payout webhooks.

Three properties are the whole point of this module, and each is implemented
rather than described:

1. **Acknowledgement is not settlement.** Only `applied` and `duplicate` mean the
   money is recorded. `accepted` means the event is durably stored and a
   reconciliation is now owed; the body says so.
2. **Late settlement is not discarded.** A success arriving after the local
   instruction expired is real money. It is recorded, marked `reconciling`, and
   queued — never dropped, never credited in the same request.
3. **Unknown references are not lost.** They enter the reconciliation queue so the
   platform can search the provider ledger.

Two structural rules hold the rest together:

* **One transaction.** The event row and every financial effect commit together,
  so a failure rolls both back. Storing the event first in its own transaction
  would let a retry hit the unique `event_id`, answer `duplicate`, and leave the
  payment uncredited while the customer's money sits at the gateway — the one
  failure this endpoint exists to prevent.
* **One disposition.** The handler decides once, stores that decision on the
  event, and derives the response body from the stored value. There is no second
  place for the answer to come from, so a replay cannot claim `settled` about
  money that never moved.

Follow-on responsibilities outside this webhook boundary:

* **Posting a late settlement.** A late settlement is recorded and marked
  `reconciling`, which is as far as this synchronous webhook boundary goes; a
  background reconciliation worker is responsible for eventually posting the
  credit and advancing the state to `LATE_SETTLED`.
* **Closing unmatched references.** Unmatched references remain queued until a
  reconciliation job resolves or expires them after `RECONCILIATION_MAX_AGE_HOURS`.
* **Top-up creation and polling endpoints.** `services.request_top_up` is a
  domain service; HTTP endpoints that expose it enforce idempotency keys,
  account-status gates, and rate limits at the view layer.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from django.core.exceptions import ImproperlyConfigured
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit.models import AuditAction, AuditLog
from apps.wallet.ledger import (
    Direction,
    EventType,
    ReferenceType,
    constraint_name,
    external_gateway_account,
    journal_key,
    post_journal,
    user_available_account,
)
from apps.wallet.models import (
    APPLIED_DISPOSITIONS,
    NEEDS_RECONCILIATION,
    PaymentStatus,
    PaymentTransaction,
    SettlementState,
    WebhookDisposition,
    WebhookEvent,
    Withdrawal,
)
from apps.wallet.providers.base import (
    PayoutCallbackOutcome,
    PayoutEvent,
    TopUpEvent,
    TopUpOutcome,
)
from apps.wallet.withdrawals import apply_payout_callback

#: The unique index on `WebhookEvent.event_id`, derived from model metadata so a
#: rename cannot silently turn every replay into a raised `IntegrityError`.
EVENT_ID_CONSTRAINT = (
    f"{WebhookEvent._meta.db_table}_{WebhookEvent._meta.get_field('event_id').column}_key"
)


@dataclass(frozen=True)
class WebhookResponse:
    """The HTTP status and response payload returned by a webhook handler.

    A dataclass rather than a DRF `Response` so the handler can be tested and
    reused without a request, and so the status code is a value the caller cannot
    restate incorrectly.
    """

    status_code: int
    body: dict[str, object] = field(default_factory=dict)


def _reconciling(reason: str) -> WebhookResponse:
    """The `202 accepted` body: recorded, and owed to a human or a job."""
    return WebhookResponse(
        202, {"status": "accepted", "settlement": "reconciling", "reason": reason}
    )


def _mismatch(code: str) -> WebhookResponse:
    """A refusal that is also an escalation: do not retry, and alert an operator."""
    return WebhookResponse(400, {"error": {"code": code}})


#: One row per `WebhookDisposition`: the webhook response table, written once.
#:
#: The import-time guard below binds this to the catalogue, so a new disposition
#: cannot exist without a body. That is the whole point: the previous shape asked
#: five constructors and a branch chain to agree, and one of them answered
#: `settlement: settled` for a payment that was never credited.
_RESPONSES: dict[str, WebhookResponse] = {
    WebhookDisposition.APPLIED_SETTLED: WebhookResponse(
        200, {"status": "applied", "settlement": "settled"}
    ),
    WebhookDisposition.APPLIED_UNSETTLED: WebhookResponse(
        200, {"status": "applied", "settlement": "unsettled"}
    ),
    WebhookDisposition.PENDING: WebhookResponse(
        200, {"status": "pending", "settlement": "unsettled"}
    ),
    WebhookDisposition.DUPLICATE: WebhookResponse(
        200, {"status": "duplicate", "settlement": "settled"}
    ),
    # A repeat of an event that never settled. Answering plain `duplicate` would say
    # `settled` about money that went back to the customer, which is the one claim
    # this module exists to avoid.
    WebhookDisposition.DUPLICATE_UNSETTLED: WebhookResponse(
        200, {"status": "duplicate", "settlement": "unsettled"}
    ),
    WebhookDisposition.LATE_SETTLEMENT: _reconciling(WebhookDisposition.LATE_SETTLEMENT),
    WebhookDisposition.UNKNOWN_REFERENCE: _reconciling(WebhookDisposition.UNKNOWN_REFERENCE),
    WebhookDisposition.SETTLED_AFTER_FAILURE: _reconciling(
        WebhookDisposition.SETTLED_AFTER_FAILURE
    ),
    WebhookDisposition.FAILURE_AFTER_SETTLEMENT: _reconciling(
        WebhookDisposition.FAILURE_AFTER_SETTLEMENT
    ),
    WebhookDisposition.AMOUNT_MISMATCH: _mismatch("AMOUNT_MISMATCH"),
    WebhookDisposition.CURRENCY_MISMATCH: _mismatch("CURRENCY_MISMATCH"),
}

if set(_RESPONSES) != set(WebhookDisposition.values):
    raise ImproperlyConfigured(
        "Every WebhookDisposition needs a response. "
        f"Missing: {sorted(set(WebhookDisposition.values) - set(_RESPONSES))}"
    )


# --- top-up ------------------------------------------------------------------


def handle_top_up(event: TopUpEvent) -> WebhookResponse:
    """Apply one normalised top-up callback.

    The event row and every financial effect commit together, so a retry after a
    failed commit re-processes rather than answering `duplicate` about work that
    never happened.
    """
    try:
        with transaction.atomic():
            stored = WebhookEvent.objects.create(
                event_id=event.event_id,
                event_type=event.event_type,
                reference=event.gateway_reference,
                payload=_event_payload(event),
            )
            disposition, subject = _judge_top_up(stored, event)
            _record(stored, disposition, subject=subject)
            return _RESPONSES[disposition]
    except IntegrityError as exc:
        if constraint_name(exc) == EVENT_ID_CONSTRAINT:
            return _replay(event.event_id)
        raise


def _judge_top_up(
    stored: WebhookEvent, event: TopUpEvent
) -> tuple[str, tuple[str, uuid.UUID] | None]:
    """Decide what this event means and apply it. Returns disposition and audit subject."""
    payment = PaymentTransaction.objects.filter(gateway_reference=event.gateway_reference).first()
    if payment is None:
        # Unknown references are never dropped; queue for reconciliation.
        return WebhookDisposition.UNKNOWN_REFERENCE, None

    subject = ("payment_transaction", payment.id)
    if event.amount != payment.amount:
        # A mismatch is never a partial credit, and it is exactly the case a human
        # must see — so it is linked, queued and audited, not merely refused.
        stored.payment = payment
        return WebhookDisposition.AMOUNT_MISMATCH, subject
    if event.currency != payment.currency:
        stored.payment = payment
        return WebhookDisposition.CURRENCY_MISMATCH, subject

    locked = PaymentTransaction.objects.select_for_update().get(pk=payment.pk)
    stored.payment = locked

    if event.outcome is TopUpOutcome.PENDING:
        return WebhookDisposition.PENDING, subject
    if event.outcome in (TopUpOutcome.FAILED, TopUpOutcome.EXPIRED):
        return _judge_failure(locked, event), subject

    return _judge_settlement(locked, event), subject


def _judge_settlement(locked: PaymentTransaction, event: TopUpEvent) -> str:
    """Post the top-up, or queue it if the instruction had already lapsed."""
    # `==`, never `is`: Django hands back a plain `str` from a `CharField`, so an
    # identity check against a `TextChoices` member is always false and would let
    # the code fall through to `post_journal` — a `DuplicateJournal` 500 the
    # provider retries forever.
    if locked.status == PaymentStatus.PAID:
        return WebhookDisposition.DUPLICATE
    if locked.status in (PaymentStatus.FAILED, PaymentStatus.EXPIRED):
        locked.settlement_state = SettlementState.RECONCILING
        locked.save(update_fields=["settlement_state"])
        return WebhookDisposition.LATE_SETTLEMENT

    journal = post_journal(
        event_type=EventType.TOP_UP,
        idempotency_key=journal_key(EventType.TOP_UP, "payment_transaction", locked.id),
        entries=[
            (external_gateway_account(), Direction.DEBIT, locked.amount),
            (
                user_available_account(locked.wallet.user),
                Direction.CREDIT,
                locked.amount,
            ),
        ],
        reference=(ReferenceType.PAYMENT_TRANSACTION, locked.id),
    )
    locked.status = PaymentStatus.PAID
    locked.settlement_state = SettlementState.SETTLED
    locked.ledger_transaction = journal
    locked.received_at = event.paid_at or timezone.now()
    locked.event_seq += 1
    locked.save(
        update_fields=[
            "status",
            "settlement_state",
            "ledger_transaction",
            "received_at",
            "event_seq",
        ]
    )
    AuditLog.objects.create(
        actor=None,
        action=AuditAction.PAYMENT_TOP_UP_APPLIED,
        object_type="payment_transaction",
        object_id=locked.id,
        metadata={"amount": locked.amount, "event_id": event.event_id},
    )
    return WebhookDisposition.APPLIED_SETTLED


def _judge_failure(locked: PaymentTransaction, event: TopUpEvent) -> str:
    """Record a failed or expired top-up without posting a ledger entry."""
    if locked.status == PaymentStatus.PAID:
        # A failure after a success is the provider contradicting itself. The
        # payment is not silently reversed; a human decides.
        return WebhookDisposition.FAILURE_AFTER_SETTLEMENT
    if locked.status in (PaymentStatus.FAILED, PaymentStatus.EXPIRED):
        return WebhookDisposition.DUPLICATE

    locked.status = (
        PaymentStatus.EXPIRED if event.outcome is TopUpOutcome.EXPIRED else PaymentStatus.FAILED
    )
    locked.settlement_state = SettlementState.UNSETTLED
    locked.event_seq += 1
    locked.save(update_fields=["status", "settlement_state", "event_seq"])
    # The event was applied — it changed the payment's state — but no money moved,
    # which is what `settlement: unsettled` says.
    return WebhookDisposition.APPLIED_UNSETTLED


# --- payout ------------------------------------------------------------------


def handle_payout(event: PayoutEvent) -> WebhookResponse:
    """Apply one normalised payout callback.

    A terminal callback on an already terminal withdrawal is a duplicate. A
    callback that contradicts the local state — `settled` on a `failed` row, or
    `failed` on a `settled` one — is recorded, **not applied**, and escalated,
    because either the payout happened twice or the local reversal was wrong.
    """
    try:
        with transaction.atomic():
            stored = WebhookEvent.objects.create(
                event_id=event.event_id,
                event_type=event.event_type,
                reference=event.provider_reference,
                payload=_payout_payload(event),
            )
            disposition, subject = _judge_payout(event)
            _record(stored, disposition, subject=subject)
            return _RESPONSES[disposition]
    except IntegrityError as exc:
        if constraint_name(exc) == EVENT_ID_CONSTRAINT:
            return _replay(event.event_id)
        raise


def _judge_payout(
    event: PayoutEvent,
) -> tuple[str, tuple[str, uuid.UUID] | None]:
    """Decide what a payout callback means and delegate transition execution.

    The lookup anchors on `provider_reference`, which the adapter fills with the
    gateway's own payout identifier — the same value a submission stored. The
    reference this platform minted is carried on the event only for the audit
    trail, because searching the column for it would match nothing a real
    callback ever sends.
    """
    withdrawal = Withdrawal.objects.filter(provider_reference=event.provider_reference).first()
    if withdrawal is None:
        return WebhookDisposition.UNKNOWN_REFERENCE, None

    subject = ("withdrawal", withdrawal.id)
    if event.outcome is PayoutCallbackOutcome.PENDING:
        return WebhookDisposition.PENDING, subject

    disposition = apply_payout_callback(
        withdrawal,
        settled=event.outcome is PayoutCallbackOutcome.SETTLED,
        failure_reason=event.failure_reason,
    )
    return disposition, subject


# --- recording the decision --------------------------------------------------


def _record(
    stored: WebhookEvent,
    disposition: str,
    *,
    subject: tuple[str, uuid.UUID] | None = None,
) -> None:
    """Write the disposition, the derived `applied` flag, and any audit row.

    `applied` is derived here rather than passed in, so the column and the
    disposition cannot disagree — the model's own constraint refuses the row if
    they ever do.
    """
    stored.disposition = disposition
    stored.applied = disposition in APPLIED_DISPOSITIONS
    stored.applied_at = timezone.now() if stored.applied else None
    stored.save(update_fields=["payment", "disposition", "applied", "applied_at"])

    if disposition in NEEDS_RECONCILIATION:
        _audit_reconciliation(stored, disposition, subject=subject)


def _audit_reconciliation(
    stored: WebhookEvent,
    disposition: str,
    *,
    subject: tuple[str, uuid.UUID] | None,
) -> None:
    """Escalate, naming the object when there is one.

    An unknown reference concerns no object, so both columns stay null: an
    `object_type` without an `object_id` is refused by the audit table's own
    constraint, and inventing an id would make the row unfindable by the history
    query it exists for.
    """
    object_type, object_id = subject if subject is not None else (None, None)

    AuditLog.objects.create(
        actor=None,
        action=AuditAction.PAYMENT_RECONCILIATION_REQUIRED,
        object_type=object_type,
        object_id=object_id,
        metadata={
            "reason": disposition,
            "event_id": stored.event_id,
            "reference": stored.reference,
        },
    )


def _replay(event_id: str) -> WebhookResponse:
    """Answer a repeated delivery from what the first one decided.

    `duplicate` means "already applied; nothing changed", so the answer is
    derived from the stored disposition rather than assumed. The mapping is not
    identity: a repeat of an *applied* event is a `duplicate`, because this
    delivery changed nothing, while a repeat of a still-`pending` event is still
    `pending`. Claiming settlement for money that never moved is the one lie this
    endpoint must not tell.
    """
    prior = WebhookEvent.objects.filter(event_id=event_id).first()
    disposition = prior.disposition if prior is not None else ""

    if disposition == WebhookDisposition.APPLIED_SETTLED:
        return _RESPONSES[WebhookDisposition.DUPLICATE]
    if disposition == WebhookDisposition.APPLIED_UNSETTLED:
        return _RESPONSES[WebhookDisposition.DUPLICATE_UNSETTLED]
    if not disposition:
        # An event row with no verdict, which the shared transaction makes
        # unreachable. Answering `duplicate` here would claim settlement for work
        # nobody did, so the provider is told to retry instead — a 500 is the
        # honest answer for "we stored something we never judged".
        #
        # This bare error body matches the webhook response format. An unhandled
        # fault leaves through the DRF exception handler instead, which emits the
        # standard four-member error envelope. Both are intentional; neither
        # should be changed into the other.
        return WebhookResponse(500, {"error": {"code": "INTERNAL_ERROR"}})
    return _RESPONSES[disposition]


def _event_payload(event: TopUpEvent) -> dict[str, object]:
    """Serialise a normalised top-up event into a JSON-compatible dictionary."""
    return {
        "event_id": event.event_id,
        "event_type": event.event_type,
        "gateway_reference": event.gateway_reference,
        "outcome": event.outcome.value,
        "amount": event.amount,
        "currency": event.currency,
        "paid_at": event.paid_at.isoformat() if event.paid_at else None,
    }


def _payout_payload(event: PayoutEvent) -> dict[str, object]:
    """Serialise a normalised payout event into a JSON-compatible dictionary.

    `provider_reference` is the gateway's own identifier and is the anchor the
    event was matched on. `caller_reference` is the reference this platform
    minted, recorded so the audit trail names both sides of the payout.
    """
    return {
        "event_id": event.event_id,
        "event_type": event.event_type,
        "provider_reference": event.provider_reference,
        "caller_reference": event.caller_reference,
        "outcome": event.outcome.value,
        "failure_reason": event.failure_reason,
    }


__all__ = [
    "EVENT_ID_CONSTRAINT",
    "WebhookResponse",
    "handle_payout",
    "handle_top_up",
]
