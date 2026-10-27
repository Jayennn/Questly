"""Tests for the dual-mode Xendit payment provider adapter.

Verifies both callback verification mechanisms (HMAC signature for offline sandbox
tests and native `x-callback-token` from the Xendit dashboard), payload normalisation
for both internal events and native Xendit wire formats, and deterministic local
instruction generation.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

import pytest
from django.test import Client, override_settings

from apps.wallet.models import PaymentStatus
from apps.wallet.providers.base import (
    PayoutCallbackOutcome,
    SignatureError,
    TopUpOutcome,
    sign,
)
from apps.wallet.providers.xendit import XenditSandbox
from tests.factories import make_user

TEST_SECRET = "xendit-test-secret-key"
TEST_WEBHOOK_TOKEN = "xendit-webhook-token-abc123xyz"


@pytest.fixture
def provider() -> XenditSandbox:
    """Return an adapter instance configured with test credentials."""
    return XenditSandbox(secret=TEST_SECRET, webhook_token=TEST_WEBHOOK_TOKEN)


def test_verify_accepts_native_xendit_callback_token(
    provider: XenditSandbox,
) -> None:
    """Callbacks sent by Xendit presenting `x-callback-token` are authenticated."""
    # Should not raise
    provider.verify(
        raw_body=b'{"status":"PAID"}',
        signature="",
        timestamp="",
        callback_token=TEST_WEBHOOK_TOKEN,
    )


def test_verify_refuses_wrong_callback_token(
    provider: XenditSandbox,
) -> None:
    """An incorrect `x-callback-token` is rejected with `SignatureError`."""
    with pytest.raises(SignatureError):
        provider.verify(
            raw_body=b'{"status":"PAID"}',
            signature="",
            timestamp="",
            callback_token="wrong-token-value",
        )


def test_verify_accepts_hmac_signature_with_fresh_timestamp(
    provider: XenditSandbox,
) -> None:
    """Internal and test callbacks signed with HMAC-SHA256 are authenticated."""
    raw = b'{"event_id":"evt-123","amount":50000}'
    ts = str(int(datetime.now(tz=UTC).timestamp()))
    sig = sign(TEST_SECRET, timestamp=ts, raw_body=raw)

    provider.verify(
        raw_body=raw,
        signature=sig,
        timestamp=ts,
    )


def test_parse_top_up_handles_native_xendit_invoice_callback(
    provider: XenditSandbox,
) -> None:
    """Xendit invoice callbacks with `external_id` and `PAID` status are normalised."""
    payload = {
        "id": "inv_671b5678abcdef",
        "external_id": "gw:c1234567-89ab-cdef-0123-456789abcdef",
        "status": "PAID",
        "amount": 50000,
        "currency": "IDR",
        "paid_at": "2026-10-27T03:00:00Z",
        "payment_method": "QRIS",
    }
    event = provider.parse_top_up(payload)

    assert event.event_id == "inv_671b5678abcdef"
    assert event.gateway_reference == "gw:c1234567-89ab-cdef-0123-456789abcdef"
    assert event.outcome == TopUpOutcome.SETTLED
    assert event.amount == 50000
    assert event.currency == "IDR"
    assert event.paid_at is not None


def test_parse_top_up_handles_native_xendit_qr_code_callback(
    provider: XenditSandbox,
) -> None:
    """Xendit QR code callbacks with nested `data.reference_id` are normalised."""
    payload = {
        "id": "evt_qr_001",
        "event": "qr.payment",
        "data": {
            "id": "qr_payment_123",
            "reference_id": "gw:d2345678-90ab-cdef-0123-456789abcdef",
            "status": "COMPLETED",
            "amount": 75000,
            "currency": "IDR",
            "created": "2026-10-27T03:15:00Z",
        },
    }
    event = provider.parse_top_up(payload)

    assert event.event_id == "evt_qr_001"
    assert event.gateway_reference == "gw:d2345678-90ab-cdef-0123-456789abcdef"
    assert event.outcome == TopUpOutcome.SETTLED
    assert event.amount == 75000
    assert event.currency == "IDR"


def test_parse_payout_handles_native_xendit_disbursement_callback(
    provider: XenditSandbox,
) -> None:
    """Xendit disbursement callbacks with `status: COMPLETED` are normalised."""
    payload = {
        "id": "disb_671b9999",
        "external_id": "pout-123456",
        "status": "COMPLETED",
        "amount": 45000,
        "bank_code": "BCA",
    }
    event = provider.parse_payout(payload)

    assert event.event_id == "disb_671b9999"
    assert event.provider_reference == "pout-123456"
    assert event.outcome == PayoutCallbackOutcome.SETTLED


def test_payment_instructions_returns_deterministic_sandbox_qr_and_links(
    provider: XenditSandbox,
) -> None:
    """In sandbox mode, deterministic payment instructions are issued without network calls."""
    qris = provider.payment_instructions(amount=50000, method="qris")
    va = provider.payment_instructions(amount=100000, method="bank_transfer")
    ewallet = provider.payment_instructions(amount=25000, method="ewallet")

    assert qris["type"] == "qris"
    assert "00020101021226SANDBOX0000000500005802ID" in str(qris["qr_string"])
    assert va["type"] == "bank_transfer"
    assert "100000" in str(va["display_text"])
    assert ewallet["type"] == "ewallet"
    assert ewallet["deep_link"] == "https://sandbox.xendit.example/pay/25000"


@pytest.mark.django_db
def test_webhook_view_authenticates_via_xendit_callback_token_header(
    client: Client,
) -> None:
    """The webhook view accepts Xendit callbacks using the `x-callback-token` header."""
    user = make_user()
    from apps.wallet.services import request_top_up

    top_up = request_top_up(
        user=user,
        amount=50000,
        payment_method="qris",
        provider=XenditSandbox(secret=TEST_SECRET, webhook_token=TEST_WEBHOOK_TOKEN),
    )

    payload = {
        "id": f"xnd_evt_{uuid.uuid4().hex[:12]}",
        "external_id": top_up.payment.gateway_reference,
        "status": "PAID",
        "amount": 50000,
        "currency": "IDR",
        "paid_at": "2026-10-27T03:30:00Z",
    }

    with override_settings(
        XENDIT_SECRET_KEY=TEST_SECRET,
        XENDIT_WEBHOOK_TOKEN=TEST_WEBHOOK_TOKEN,
    ):
        response = client.post(
            "/api/payments/webhook",
            data=json.dumps(payload),
            content_type="application/json",
            headers={"x-callback-token": TEST_WEBHOOK_TOKEN},
        )

    assert response.status_code == 200
    assert response.json() == {"status": "applied", "settlement": "settled"}
    top_up.payment.refresh_from_db()
    assert top_up.payment.status == PaymentStatus.PAID
