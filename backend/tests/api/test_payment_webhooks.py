"""Top-up requests, and the callbacks that settle them.

Money in only. The payout direction has its own module, because the two raise
different questions: a top-up must not credit twice or credit before the money
arrives, while a payout must not pay twice and must not return funds it never
proved it kept. The signed delivery helper these tests use is shared, so both
suites sign exactly what the adapter verifies.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from django.conf import settings
from django.test import Client

from apps.accounts.models import User
from apps.audit.models import AuditAction, AuditLog
from apps.wallet.ledger import (
    EventType,
    account_balance,
    user_available_account,
)
from apps.wallet.models import (
    PaymentStatus,
    PaymentTransaction,
    SettlementState,
    WebhookDisposition,
    WebhookEvent,
)
from apps.wallet.providers.base import (
    CallbackCredentials,
    PayoutEvent,
    TopUpEvent,
    sign,
)
from apps.wallet.providers.xendit import XenditProvider
from apps.wallet.services import request_top_up
from apps.wallet.withdrawals import (
    PayoutResult,
)
from tests.escrow.ledger_assertions import assert_money_is_conserved
from tests.factories import make_user
from tests.webhook_delivery import SECRET, now_timestamp, post_signed

TOP_UP_URL = "/api/payments/webhook"

#: The signed delivery helper is shared with the payout suite; each URL stays
#: beside the tests that use it, so a reader sees which endpoint a suite is about.


@pytest.fixture
def provider() -> XenditProvider:
    """Return a sandbox payment provider configured with the test secret."""
    return XenditProvider(secret=SECRET)


def _payment(user: User, amount: int = 50_000) -> PaymentTransaction:
    """Create a pending QRIS top-up payment transaction for the given user."""
    return request_top_up(
        user=user,
        amount=amount,
        payment_method="qris",
        provider=XenditProvider(secret=SECRET),
    ).payment


def _settled_payload(
    payment: PaymentTransaction, *, event_id: str | None = None
) -> dict[str, object]:
    """Build a settled top-up webhook payload for the given payment transaction."""
    return {
        "event_id": event_id or f"evt_{uuid.uuid4()}",
        "event_type": "payment.settled",
        "gateway_reference": payment.gateway_reference,
        "transaction_status": "settlement",
        "amount": payment.amount,
        "currency": "IDR",
        "paid_at": "2026-10-20T07:18:41Z",
    }


# --- Top-up requests create payment instructions without moving money --------


@pytest.mark.django_db
def test_a_top_up_request_changes_no_balance(provider: XenditProvider) -> None:
    """Verify that requesting a top-up creates a pending payment without crediting."""
    user = make_user()

    top_up = request_top_up(user=user, amount=50_000, payment_method="qris", provider=provider)

    assert top_up.payment.status == PaymentStatus.PENDING
    assert top_up.payment.gateway_reference.startswith("gw:")
    assert top_up.instructions["type"] == "qris"
    assert account_balance(user_available_account(user)) == 0
    assert top_up.payment.ledger_transaction is None


@pytest.mark.django_db
def test_a_top_up_outside_the_bounds_is_refused(provider: XenditProvider) -> None:
    """Verify that top-up amounts outside the allowed bounds fail validation."""
    from apps.accounts.exceptions import ApiError

    user = make_user()

    for amount in (9_999, 10_000_001):
        with pytest.raises(ApiError) as caught:
            request_top_up(user=user, amount=amount, payment_method="qris", provider=provider)
        assert caught.value.code == "VALIDATION_ERROR"


@pytest.mark.django_db
def test_an_unknown_payment_method_is_refused(provider: XenditProvider) -> None:
    """Verify that requesting a top-up with an unknown payment method returns 400."""
    from apps.accounts.exceptions import ApiError

    with pytest.raises(ApiError) as caught:
        request_top_up(user=make_user(), amount=50_000, payment_method="cash", provider=provider)
    assert caught.value.code == "VALIDATION_ERROR"


@pytest.mark.django_db
def test_a_gateway_without_instructions_leaves_no_payment(
    provider: XenditProvider,
) -> None:
    """Verify that an empty gateway instruction response raises 503 and rolls back."""
    from apps.accounts.exceptions import ApiError
    from apps.wallet.providers.base import PaymentProvider

    class Silent(PaymentProvider):
        """Stub payment provider that returns empty payment instructions."""

        name = "silent"

        def verify(self, *, raw_body: bytes, credentials: CallbackCredentials) -> None:
            """Fail if webhook signature verification is called on this stub."""
            raise AssertionError("not used")

        def parse_top_up(self, payload: dict[str, object]) -> TopUpEvent:
            """Fail if top-up payload parsing is called on this stub."""
            raise AssertionError("not used")

        def parse_payout(self, payload: dict[str, object]) -> PayoutEvent:
            """Fail if payout payload parsing is called on this stub."""
            raise AssertionError("not used")

        def payment_instructions(
            self, *, amount: int, method: str, reference: str
        ) -> dict[str, object]:
            """Return an empty dictionary to simulate missing gateway instructions."""
            return {}

        def submit_payout(
            self,
            *,
            amount: int,
            destination: object,
            reference: str,
            idempotency_key: str,
        ) -> PayoutResult:
            """Fail if this stub is ever asked to send money out."""
            raise AssertionError("not used")

    user = make_user()
    with pytest.raises(ApiError) as caught:
        request_top_up(user=user, amount=50_000, payment_method="qris", provider=Silent())

    assert caught.value.code == "DEPENDENCY_UNAVAILABLE"
    assert caught.value.status_code == 503
    assert PaymentTransaction.objects.count() == 0


# --- Top-up webhook dispositions and settlement handling ---------------------


@pytest.mark.django_db
def test_a_settlement_credits_the_wallet_and_answers_applied(client: Client) -> None:
    """Verify that a settled top-up credits the wallet and returns status applied."""
    user = make_user()
    payment = _payment(user)

    response = post_signed(client, TOP_UP_URL, _settled_payload(payment))

    assert response.status_code == 200
    assert response.json() == {"status": "applied", "settlement": "settled"}
    assert account_balance(user_available_account(user)) == 50_000
    payment.refresh_from_db()
    assert payment.status == PaymentStatus.PAID
    assert payment.settlement_state == SettlementState.SETTLED
    assert payment.ledger_transaction is not None
    assert payment.received_at is not None
    assert_money_is_conserved()


@pytest.mark.django_db
def test_the_settlement_posts_one_balanced_top_up_journal(client: Client) -> None:
    """Verify that a settled top-up posts one balanced journal with the payment key."""
    user = make_user()
    payment = _payment(user)

    post_signed(client, TOP_UP_URL, _settled_payload(payment))

    payment.refresh_from_db()
    journal = payment.ledger_transaction
    assert journal is not None
    assert journal.event_type == EventType.TOP_UP
    assert journal.idempotency_key == f"top_up:payment_transaction:{payment.id}"
    assert journal.entries.count() == 2


@pytest.mark.django_db
def test_the_same_event_id_twice_answers_duplicate_and_credits_once(
    client: Client,
) -> None:
    """Verify that a repeated webhook event_id answers duplicate and credits once."""
    user = make_user()
    payment = _payment(user)
    payload = _settled_payload(payment, event_id="evt_repeat")

    first = post_signed(client, TOP_UP_URL, payload)
    second = post_signed(client, TOP_UP_URL, payload)

    assert first.json() == {"status": "applied", "settlement": "settled"}
    assert second.status_code == 200
    assert second.json() == {"status": "duplicate", "settlement": "settled"}
    assert account_balance(user_available_account(user)) == 50_000
    assert WebhookEvent.objects.filter(event_id="evt_repeat").count() == 1


@pytest.mark.django_db
def test_a_pending_callback_changes_no_state(client: Client) -> None:
    """Verify that a pending payment callback records the event without posting."""
    user = make_user()
    payment = _payment(user)
    payload = _settled_payload(payment)
    payload["event_type"] = "payment.pending"
    payload["transaction_status"] = "pending"
    payload.pop("paid_at")

    response = post_signed(client, TOP_UP_URL, payload)

    assert response.status_code == 200
    assert response.json() == {"status": "pending", "settlement": "unsettled"}
    assert account_balance(user_available_account(user)) == 0
    payment.refresh_from_db()
    assert payment.status == PaymentStatus.PENDING
    assert WebhookEvent.objects.count() == 1


@pytest.mark.django_db
def test_a_late_settlement_is_recorded_and_not_credited(client: Client) -> None:
    """Verify that a settlement arriving after local expiry is queued to reconcile."""
    user = make_user()
    payment = _payment(user)
    PaymentTransaction.objects.filter(pk=payment.pk).update(status=PaymentStatus.EXPIRED)

    response = post_signed(client, TOP_UP_URL, _settled_payload(payment))

    assert response.status_code == 202
    assert response.json() == {
        "status": "accepted",
        "settlement": "reconciling",
        "reason": "late_settlement",
    }
    # Not credited in this request, and not silently dropped either.
    assert account_balance(user_available_account(user)) == 0
    event = WebhookEvent.objects.get()
    assert event.applied is False
    assert event.disposition == WebhookDisposition.LATE_SETTLEMENT
    payment.refresh_from_db()
    assert payment.settlement_state == SettlementState.RECONCILING
    assert AuditLog.objects.filter(action=AuditAction.PAYMENT_RECONCILIATION_REQUIRED).exists()


@pytest.mark.django_db
def test_an_unknown_reference_is_queued_not_lost(client: Client) -> None:
    """Verify that a settlement with an unknown gateway reference is queued as 202."""
    payload = {
        "event_id": f"evt_{uuid.uuid4()}",
        "event_type": "payment.settled",
        "gateway_reference": f"gw:{uuid.uuid4()}",
        "transaction_status": "settlement",
        "amount": 50_000,
        "currency": "IDR",
        "paid_at": "2026-10-20T07:18:41Z",
    }

    response = post_signed(client, TOP_UP_URL, payload)

    assert response.status_code == 202
    assert response.json()["reason"] == "unknown_reference"
    event = WebhookEvent.objects.get()
    assert event.payment is None
    assert event.disposition == WebhookDisposition.UNKNOWN_REFERENCE


@pytest.mark.django_db
def test_an_amount_mismatch_is_refused_and_credits_nothing(client: Client) -> None:
    """Verify that a settlement with a mismatched amount returns 400 and no credit."""
    user = make_user()
    payment = _payment(user)
    payload = _settled_payload(payment)
    payload["amount"] = 49_000

    response = post_signed(client, TOP_UP_URL, payload)

    assert response.status_code == 400
    assert response.json() == {"error": {"code": "AMOUNT_MISMATCH"}}
    assert account_balance(user_available_account(user)) == 0


@pytest.mark.django_db
def test_a_currency_mismatch_is_refused(client: Client) -> None:
    """Verify that a callback with a non-IDR currency fails with CURRENCY_MISMATCH."""
    user = make_user()
    payment = _payment(user)
    payload = _settled_payload(payment)
    payload["currency"] = "USD"

    response = post_signed(client, TOP_UP_URL, payload)

    assert response.status_code == 400
    assert response.json() == {"error": {"code": "CURRENCY_MISMATCH"}}
    assert account_balance(user_available_account(user)) == 0


@pytest.mark.django_db
def test_a_bad_signature_is_refused_before_anything_is_stored(client: Client) -> None:
    """Verify that a callback with an invalid signature fails before storage."""
    user = make_user()
    payment = _payment(user)
    raw = json.dumps(_settled_payload(payment)).encode()

    response = client.post(
        TOP_UP_URL,
        data=raw,
        content_type="application/json",
        headers={
            "X-Callback-Signature": "not-a-real-signature",
            "X-Callback-Timestamp": now_timestamp(),
        },
    )

    assert response.status_code == 400
    assert response.json() == {"error": {"code": "INVALID_SIGNATURE"}}
    assert WebhookEvent.objects.count() == 0
    assert account_balance(user_available_account(user)) == 0


@pytest.mark.django_db
def test_a_stale_timestamp_is_refused_even_with_a_valid_signature(
    client: Client,
) -> None:
    """Verify that a callback with an expired timestamp fails with INVALID_SIGNATURE."""
    user = make_user()
    payment = _payment(user)
    stale = str(int((datetime.now(tz=UTC) - timedelta(minutes=6)).timestamp()))

    response = post_signed(client, TOP_UP_URL, _settled_payload(payment), timestamp=stale)

    assert response.status_code == 400
    assert response.json() == {"error": {"code": "INVALID_SIGNATURE"}}
    assert account_balance(user_available_account(user)) == 0


@pytest.mark.django_db
def test_a_failure_event_posts_no_ledger_entry(client: Client) -> None:
    """Verify that a payment failure callback marks the payment failed with no entry."""
    user = make_user()
    payment = _payment(user)
    payload = _settled_payload(payment)
    payload["event_type"] = "payment.failed"
    payload["transaction_status"] = "deny"
    payload.pop("paid_at")

    response = post_signed(client, TOP_UP_URL, payload)

    assert response.status_code == 200
    assert response.json() == {"status": "applied", "settlement": "unsettled"}
    payment.refresh_from_db()
    assert payment.status == PaymentStatus.FAILED
    assert payment.ledger_transaction is None
    assert account_balance(user_available_account(user)) == 0


@pytest.mark.django_db
def test_a_settlement_after_a_failure_is_reconciled_not_credited(
    client: Client,
) -> None:
    """A provider contradicting itself is escalated, never silently applied."""
    user = make_user()
    payment = _payment(user)
    PaymentTransaction.objects.filter(pk=payment.pk).update(status=PaymentStatus.FAILED)

    response = post_signed(client, TOP_UP_URL, _settled_payload(payment))

    assert response.status_code == 202
    assert response.json()["reason"] == "late_settlement"
    assert account_balance(user_available_account(user)) == 0


@pytest.mark.django_db
def test_the_callback_echoes_no_account_data(client: Client) -> None:
    """Verify that webhook responses omit user identifiers, references, and balances."""
    user = make_user()
    payment = _payment(user)

    body = post_signed(client, TOP_UP_URL, _settled_payload(payment)).json()

    assert set(body) == {"status", "settlement"}
    text = json.dumps(body)
    for leaked in (str(user.id), payment.gateway_reference, "balance", "ledger"):
        assert leaked not in text


@pytest.mark.django_db
def test_a_second_settlement_with_a_new_event_id_is_a_duplicate(
    client: Client,
) -> None:
    """Verify that a second settlement for the same reference answers duplicate."""
    user = make_user()
    payment = _payment(user)
    first = post_signed(client, TOP_UP_URL, _settled_payload(payment))
    assert first.json() == {"status": "applied", "settlement": "settled"}

    second = post_signed(client, TOP_UP_URL, _settled_payload(payment))

    assert second.status_code == 200
    assert second.json() == {"status": "duplicate", "settlement": "settled"}
    assert account_balance(user_available_account(user)) == 50_000
    assert_money_is_conserved()

    # The second event must also be linked to the payment so an operator can find it.
    assert WebhookEvent.objects.count() == 2
    for event in WebhookEvent.objects.all():
        assert event.payment_id == payment.id
        assert event.applied is (event.disposition == WebhookDisposition.APPLIED_SETTLED)


@pytest.mark.django_db
def test_a_failure_after_a_settlement_is_escalated_not_500(client: Client) -> None:
    """The same `is` defect made this branch unreachable, so it 500'd instead.

    A provider contradicting itself is exactly the case a human must see, and it
    was the case the platform answered with an unhandled exception.
    """
    user = make_user()
    payment = _payment(user)
    post_signed(client, TOP_UP_URL, _settled_payload(payment))

    payload = _settled_payload(payment)
    payload["event_type"] = "payment.failed"
    payload["transaction_status"] = "deny"
    payload.pop("paid_at")
    response = post_signed(client, TOP_UP_URL, payload)

    assert response.status_code == 202
    assert response.json() == {
        "status": "accepted",
        "settlement": "reconciling",
        "reason": "failure_after_settlement",
    }
    payment.refresh_from_db()
    assert payment.status == PaymentStatus.PAID
    assert payment.ledger_transaction is not None
    assert account_balance(user_available_account(user)) == 50_000
    assert AuditLog.objects.filter(action=AuditAction.PAYMENT_RECONCILIATION_REQUIRED).exists()


@pytest.mark.django_db
def test_a_replayed_pending_event_does_not_claim_settlement(client: Client) -> None:
    """`duplicate` is a verdict about the *event*, so it must not invent money.

    The old code answered a constant `{"duplicate","settled"}` for any repeat,
    including a `pending` callback for a payment that was never credited.
    """
    user = make_user()
    payment = _payment(user)
    payload = _settled_payload(payment, event_id="evt_pending_repeat")
    payload["event_type"] = "payment.pending"
    payload["transaction_status"] = "pending"
    payload.pop("paid_at")

    first = post_signed(client, TOP_UP_URL, payload)
    second = post_signed(client, TOP_UP_URL, payload)

    assert first.json() == {"status": "pending", "settlement": "unsettled"}
    assert second.json() == {"status": "pending", "settlement": "unsettled"}
    assert account_balance(user_available_account(user)) == 0


@pytest.mark.django_db
def test_a_malformed_body_with_a_valid_signature_is_a_validation_error(
    client: Client,
) -> None:
    """An authentic body that is not an object is a provider bug, not a 500."""
    raw = json.dumps([1, 2, 3]).encode()
    ts = now_timestamp()

    response = client.post(
        TOP_UP_URL,
        data=raw,
        content_type="application/json",
        headers={
            "X-Callback-Signature": sign(settings.XENDIT_SECRET_KEY, timestamp=ts, raw_body=raw),
            "X-Callback-Timestamp": ts,
        },
    )

    assert response.status_code == 400
    assert response.json() == {"error": {"code": "VALIDATION_ERROR"}}


@pytest.mark.django_db
def test_a_settlement_without_a_known_status_is_refused(client: Client) -> None:
    """No fallback to `event_type`: a label must not decide that money arrived."""
    user = make_user()
    payment = _payment(user)
    payload = _settled_payload(payment)
    payload["transaction_status"] = "authorize"

    response = post_signed(client, TOP_UP_URL, payload)

    assert response.status_code == 400
    assert response.json() == {"error": {"code": "VALIDATION_ERROR"}}
    assert account_balance(user_available_account(user)) == 0


def test_an_empty_server_key_refuses_to_construct() -> None:
    """An empty HMAC key is computable by anyone reading the repository."""
    from django.core.exceptions import ImproperlyConfigured

    with pytest.raises(ImproperlyConfigured):
        XenditProvider(secret="")


@pytest.mark.django_db
def test_a_pending_event_is_not_recorded_as_applied(client: Client) -> None:
    """`applied` means the event posted a financial change; a pending one does not."""
    user = make_user()
    payment = _payment(user)
    payload = _settled_payload(payment)
    payload["event_type"] = "payment.pending"
    payload["transaction_status"] = "pending"
    payload.pop("paid_at")

    post_signed(client, TOP_UP_URL, payload)

    event = WebhookEvent.objects.get()
    assert event.disposition == WebhookDisposition.PENDING
    assert event.applied is False
    assert event.applied_at is None


@pytest.mark.django_db
def test_a_mismatch_is_audited_so_a_human_can_find_it(client: Client) -> None:
    """Verify that an amount mismatch records the event and writes an audit alert."""
    user = make_user()
    payment = _payment(user)
    payload = _settled_payload(payment)
    payload["amount"] = 49_000

    post_signed(client, TOP_UP_URL, payload)

    event = WebhookEvent.objects.get()
    assert event.disposition == WebhookDisposition.AMOUNT_MISMATCH
    assert event.applied is False
    assert event.payment_id == payment.id
    assert AuditLog.objects.filter(
        action=AuditAction.PAYMENT_RECONCILIATION_REQUIRED,
        object_id=payment.id,
    ).exists()


@pytest.mark.django_db
def test_a_failed_commit_leaves_no_event_row_and_is_not_labelled_duplicate(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify that the webhook event row and ledger entries commit atomically.

    This is the module's central claim and it was enforced by prose only — moving
    the insert into its own transaction left the whole suite green. The failure it
    guards against is the worst one here: if the event row survives a failed
    commit, the retry hits the unique `event_id`, gets `duplicate`, and the
    provider stops retrying while the customer's money sits at the gateway.
    """
    user = make_user()
    payment = _payment(user)
    payload = _settled_payload(payment, event_id="evt_rollback")

    def explode(*args: object, **kwargs: object) -> None:
        """Raise an unexpected error to simulate a ledger failure during settlement."""
        raise RuntimeError("the ledger is unavailable")

    monkeypatch.setattr("apps.wallet.webhooks.post_journal", explode)

    failed = post_signed(client, TOP_UP_URL, payload)

    assert failed.status_code == 500
    # The event row rolled back with the money, so the retry re-processes.
    assert WebhookEvent.objects.count() == 0
    assert account_balance(user_available_account(user)) == 0

    monkeypatch.undo()
    retried = post_signed(client, TOP_UP_URL, payload)

    assert retried.status_code == 200
    assert retried.json() == {"status": "applied", "settlement": "settled"}
    assert account_balance(user_available_account(user)) == 50_000
    assert_money_is_conserved()


@pytest.mark.django_db
def test_applying_a_top_up_audits_the_documented_action(client: Client) -> None:
    """Verify that applying a top-up writes a payment_top_up_applied audit entry."""
    user = make_user()
    payment = _payment(user)

    post_signed(client, TOP_UP_URL, _settled_payload(payment, event_id="evt_audited"))

    entry = AuditLog.objects.get(action=AuditAction.PAYMENT_TOP_UP_APPLIED)
    assert entry.object_type == "payment_transaction"
    assert entry.object_id == payment.id
    assert entry.metadata["amount"] == 50_000
    assert entry.metadata["event_id"] == "evt_audited"


@pytest.mark.django_db
def test_an_unjudged_event_is_never_answered_as_duplicate() -> None:
    """A stored event with no verdict is a contradiction, not a settled duplicate.

    Unreachable through the endpoint, because the row and the verdict share a
    transaction — which is exactly why it is asserted here rather than left to
    prose: `_replay` is what a provider's retry reaches, and answering
    `duplicate`/`settled` for work nobody did is the one lie this module forbids.
    """
    from apps.wallet.webhooks import _replay

    response = _replay("evt_that_was_never_written")

    assert response.status_code == 500
    assert response.body == {"error": {"code": "INTERNAL_ERROR"}}
