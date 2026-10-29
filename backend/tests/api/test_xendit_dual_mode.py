"""Tests for the Xendit provider adapter.

The adapter is the only component that knows the gateway's wire format, so these
tests pin that knowledge down: which envelopes are recognised, what each status
means, what is refused rather than guessed, and what the two modes do. The live
mode is exercised with the socket replaced, because a test that depends on the
gateway being reachable is a test that fails for the wrong reason.
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from datetime import UTC, datetime
from typing import Any

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.test import Client, override_settings

from apps.accounts.exceptions import ApiError
from apps.wallet.models import PaymentStatus
from apps.wallet.providers import xendit as xendit_module
from apps.wallet.providers.base import (
    CallbackCredentials,
    PayoutCallbackOutcome,
    SignatureError,
    TopUpOutcome,
    sign,
)
from apps.wallet.providers.xendit import Envelope, XenditProvider, envelope_of
from apps.wallet.serializers import WithdrawalRequestSerializer
from apps.wallet.services import request_top_up
from apps.wallet.webhooks import handle_top_up
from tests.factories import make_user

SECRET = "xendit-adapter-test-secret"
WEBHOOK_TOKEN = "xendit-adapter-test-token"
REFERENCE = "gw:11111111-2222-3333-4444-555555555555"


@pytest.fixture
def provider() -> XenditProvider:
    """Return a sandbox-mode adapter with fixed credentials."""
    return XenditProvider(secret=SECRET, webhook_token=WEBHOOK_TOKEN, mode="sandbox")


def _credentials(**overrides: str) -> CallbackCredentials:
    """Build callback credentials, defaulting every field to absent."""
    values = {"signature": "", "timestamp": "", "callback_token": ""}
    values.update(overrides)
    return CallbackCredentials(**values)


def _signed(secret: str, body: bytes) -> CallbackCredentials:
    """Build credentials carrying a valid signature over `body`."""
    timestamp = str(int(datetime.now(tz=UTC).timestamp()))
    return _credentials(
        signature=sign(secret, timestamp=timestamp, raw_body=body),
        timestamp=timestamp,
    )


# --- authentication --------------------------------------------------------


def test_a_matching_callback_token_authenticates(provider: XenditProvider) -> None:
    """The dashboard sends a token and nothing else, so it must be accepted."""
    provider.verify(
        raw_body=b'{"status":"PAID"}', credentials=_credentials(callback_token=WEBHOOK_TOKEN)
    )


def test_a_wrong_callback_token_is_refused(provider: XenditProvider) -> None:
    """A token that does not match proves nothing."""
    with pytest.raises(SignatureError):
        provider.verify(
            raw_body=b'{"status":"PAID"}',
            credentials=_credentials(callback_token="not-the-token"),
        )


def test_a_valid_signature_authenticates(provider: XenditProvider) -> None:
    """A body signed with the shared secret and a fresh timestamp is accepted."""
    body = b'{"transaction_status":"settlement"}'
    provider.verify(raw_body=body, credentials=_signed(SECRET, body))


def test_a_stale_timestamp_is_refused_even_when_signed(provider: XenditProvider) -> None:
    """A captured body cannot be replayed forever by refreshing the clock."""
    body = b'{"transaction_status":"settlement"}'
    stale = str(int(datetime.now(tz=UTC).timestamp()) - 3600)
    with pytest.raises(SignatureError):
        provider.verify(
            raw_body=body,
            credentials=_credentials(
                signature=sign(SECRET, timestamp=stale, raw_body=body), timestamp=stale
            ),
        )


def test_no_credentials_at_all_is_refused(provider: XenditProvider) -> None:
    """An unauthenticated callback never reaches the parser."""
    with pytest.raises(SignatureError):
        provider.verify(raw_body=b"{}", credentials=_credentials())


# --- envelope detection ----------------------------------------------------


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({"transaction_status": "settlement"}, Envelope.INTERNAL),
        ({"event": "qr.payment", "data": {}}, Envelope.NESTED),
        ({"event": "v3_payout.succeeded", "data": {}}, Envelope.NESTED),
        ({"id": "x", "external_id": "y", "status": "PAID"}, Envelope.FLAT),
    ],
)
def test_a_recognised_envelope_is_classified(payload: dict[str, Any], expected: Envelope) -> None:
    """Detection reads positive evidence, so each shape has one answer."""
    assert envelope_of(payload) is expected


def test_an_unrecognised_body_is_refused() -> None:
    """A body that matches no envelope is an error, not a pending payment."""
    with pytest.raises(ValueError):
        envelope_of({"something": "else"})


# --- top-up callbacks ------------------------------------------------------


def test_a_flat_invoice_callback_is_normalised(provider: XenditProvider) -> None:
    """An invoice callback carries the reference the platform minted."""
    event = provider.parse_top_up(
        {
            "id": "inv_01",
            "external_id": REFERENCE,
            "status": "PAID",
            "amount": 50_000,
            "currency": "IDR",
            "paid_at": "2026-10-27T03:00:00Z",
        }
    )

    assert event.event_id == "inv_01"
    assert event.gateway_reference == REFERENCE
    assert event.outcome is TopUpOutcome.SETTLED
    assert event.amount == 50_000
    assert event.currency == "IDR"
    assert event.paid_at is not None


def test_a_nested_qr_callback_is_normalised(provider: XenditProvider) -> None:
    """A QR event carries its reference and status inside `data`."""
    event = provider.parse_top_up(
        {
            "id": "evt_qr_01",
            "event": "qr.payment",
            "data": {
                "reference_id": REFERENCE,
                "status": "SUCCEEDED",
                "amount": 75_000,
                "currency": "IDR",
                "created": "2026-10-27T03:15:00Z",
            },
        }
    )

    assert event.event_id == "evt_qr_01"
    assert event.gateway_reference == REFERENCE
    assert event.outcome is TopUpOutcome.SETTLED
    assert event.amount == 75_000


@pytest.mark.parametrize("status", ["PAID", "SETTLED", "SUCCEEDED", "COMPLETED"])
def test_every_settled_spelling_means_settled(provider: XenditProvider, status: str) -> None:
    """The gateway has more than one word for "the money arrived"."""
    event = provider.parse_top_up(
        {
            "id": "inv_02",
            "external_id": REFERENCE,
            "status": status,
            "amount": 10_000,
            "currency": "IDR",
        }
    )

    assert event.outcome is TopUpOutcome.SETTLED


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("EXPIRED", TopUpOutcome.EXPIRED),
        ("FAILED", TopUpOutcome.FAILED),
        ("DENIED", TopUpOutcome.FAILED),
        ("PENDING", TopUpOutcome.PENDING),
    ],
)
def test_the_other_known_statuses_map_to_their_own_outcome(
    provider: XenditProvider, status: str, expected: TopUpOutcome
) -> None:
    """A refusal and a wait are different answers and must not be conflated."""
    event = provider.parse_top_up(
        {
            "id": "inv_03",
            "external_id": REFERENCE,
            "status": status,
            "amount": 10_000,
            "currency": "IDR",
        }
    )

    assert event.outcome is expected


@pytest.mark.parametrize("status", ["REFUNDED", "SOMETHING_NEW", ""])
def test_an_unreadable_status_is_refused_not_guessed(provider: XenditProvider, status: str) -> None:
    """A status the adapter has never seen is an error, not a default outcome.

    `REFUNDED` is listed deliberately: money moving back is not a failure, and
    folding it into one silently would hide a real movement of funds.
    """
    with pytest.raises(ValueError):
        provider.parse_top_up(
            {
                "id": "inv_03",
                "external_id": REFERENCE,
                "status": status,
                "amount": 10_000,
                "currency": "IDR",
            }
        )


def test_a_callback_without_a_currency_is_refused(provider: XenditProvider) -> None:
    """Assuming rupiah would turn a foreign-currency callback into a silent loss."""
    with pytest.raises(ValueError):
        provider.parse_top_up(
            {"id": "inv_04", "external_id": REFERENCE, "status": "PAID", "amount": 10_000}
        )


def test_a_callback_without_an_event_id_is_refused(provider: XenditProvider) -> None:
    """An invented identifier would defeat replay detection entirely."""
    with pytest.raises(ValueError):
        provider.parse_top_up(
            {
                "event": "qr.payment",
                "data": {
                    "reference_id": REFERENCE,
                    "status": "SUCCEEDED",
                    "amount": 10_000,
                    "currency": "IDR",
                },
            }
        )


def test_the_internal_envelope_still_speaks_its_own_vocabulary(
    provider: XenditProvider,
) -> None:
    """The project's own envelope is unchanged, so existing callbacks keep working."""
    event = provider.parse_top_up(
        {
            "event_id": "evt-1",
            "event_type": "payment.settled",
            "transaction_status": "settlement",
            "gateway_reference": REFERENCE,
            "amount": 20_000,
            "currency": "IDR",
        }
    )

    assert event.outcome is TopUpOutcome.SETTLED
    assert event.event_type == "payment.settled"


# --- payout callbacks ------------------------------------------------------


def test_a_flat_disbursement_callback_is_normalised(provider: XenditProvider) -> None:
    """A completed disbursement means the payout left the platform.

    The anchor is the gateway's own `id`, which is what the row stores;
    `external_id` is the reference this platform minted and is kept for
    reconciliation and audit.
    """
    event = provider.parse_payout(
        {"id": "disb_01", "external_id": "pout-1", "status": "COMPLETED", "amount": 45_000}
    )

    assert event.provider_reference == "disb_01"
    assert event.caller_reference == "pout-1"
    assert event.outcome is PayoutCallbackOutcome.SETTLED


def test_a_failed_disbursement_carries_its_reason(provider: XenditProvider) -> None:
    """The failure code is what an operator needs in order to act."""
    event = provider.parse_payout(
        {
            "id": "disb_02",
            "external_id": "pout-2",
            "status": "FAILED",
            "failure_code": "INVALID_DESTINATION",
        }
    )

    assert event.outcome is PayoutCallbackOutcome.FAILED
    assert event.failure_reason == "INVALID_DESTINATION"


def test_a_nested_payout_event_uses_the_provider_identifier(
    provider: XenditProvider,
) -> None:
    """A v3 payout event has no top-level id, so `data.payout_id` identifies it.

    The gateway's own identifier is the anchor; `data.reference_id` is the
    reference this platform minted and is carried for reconciliation.
    """
    event = provider.parse_payout(
        {
            "event": "v3_payout.succeeded",
            "created": "2026-10-27T03:30:00Z",
            "data": {
                "payout_id": "payout_abc",
                "reference_id": "pout-3",
                "status": "SUCCEEDED",
            },
        }
    )

    assert event.event_id == "payout_abc"
    assert event.provider_reference == "payout_abc"
    assert event.caller_reference == "pout-3"
    assert event.outcome is PayoutCallbackOutcome.SETTLED


def test_an_unreadable_payout_status_is_refused(provider: XenditProvider) -> None:
    """A payout is money leaving; an unknown status must not become "pending"."""
    with pytest.raises(ValueError):
        provider.parse_payout({"id": "disb_03", "external_id": "pout-4", "status": "REVERSED"})


# --- instructions and modes ------------------------------------------------


def test_sandbox_instructions_are_deterministic(provider: XenditProvider) -> None:
    """Sandbox mode never opens a socket, so a test can assert the exact output."""
    qris = provider.payment_instructions(amount=50_000, method="qris", reference=REFERENCE)
    transfer = provider.payment_instructions(
        amount=100_000, method="bank_transfer", reference=REFERENCE
    )
    ewallet = provider.payment_instructions(amount=25_000, method="ewallet", reference=REFERENCE)

    assert qris["type"] == "qris"
    assert "000000050000" in str(qris["qr_string"])
    assert transfer["type"] == "bank_transfer"
    assert "100000" in str(transfer["display_text"])
    assert ewallet["deep_link"] == "https://sandbox.xendit.example/pay/25000"


def test_an_unknown_method_is_refused(provider: XenditProvider) -> None:
    """Inventing instructions for a method nobody configured would be worse."""
    with pytest.raises(ValueError):
        provider.payment_instructions(amount=10_000, method="carrier_pigeon", reference=REFERENCE)


def test_the_mode_comes_from_configuration_not_from_the_key() -> None:
    """A credential prefix must not decide whether real money moves."""
    sandbox = XenditProvider(secret="xnd_production_abc", mode="sandbox")
    live = XenditProvider(secret="anything", mode="live")

    assert sandbox.is_live is False
    assert live.is_live is True


def test_an_unknown_mode_is_a_startup_error() -> None:
    """A typo in the mode must fail loudly, not fall back to a default."""
    with pytest.raises(ImproperlyConfigured):
        XenditProvider(secret=SECRET, mode="production")


def test_an_empty_secret_refuses_to_construct() -> None:
    """An HMAC under an empty key is computable by anyone reading the repository."""
    with pytest.raises(ImproperlyConfigured):
        XenditProvider(secret="", mode="sandbox")


# --- the live mode, with the socket replaced -------------------------------


class _FakeResponse:
    """A minimal stand-in for the response object `urlopen` returns."""

    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = json.dumps(payload).encode()

    def read(self) -> bytes:
        """Return the canned response body."""
        return self._payload

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None


def test_live_instructions_send_the_callers_reference(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The gateway must echo back the reference the payment row stores.

    An adapter that minted its own identifier would create an invoice nobody can
    match to a callback, so every live top-up would sit in reconciliation forever.
    """
    captured: dict[str, Any] = {}

    def fake_urlopen(request: urllib.request.Request, timeout: int = 0) -> _FakeResponse:
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        raw = request.data
        assert isinstance(raw, bytes)
        captured["body"] = json.loads(raw.decode())
        captured["auth"] = request.headers.get("Authorization")
        return _FakeResponse(
            {"id": "inv_live", "invoice_url": "https://invoice.xendit.co/inv_live"}
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    live = XenditProvider(secret=SECRET, mode="live")

    instructions = live.payment_instructions(amount=50_000, method="qris", reference=REFERENCE)

    assert captured["url"] == xendit_module.INVOICE_API_URL
    assert captured["body"]["external_id"] == REFERENCE
    assert captured["body"]["amount"] == 50_000
    assert captured["body"]["currency"] == "IDR"
    assert captured["timeout"] > 0
    assert captured["auth"].startswith("Basic ")
    assert instructions["deep_link"] == "https://invoice.xendit.co/inv_live"
    # A hosted invoice page renders the QR itself; a locally invented QR string
    # would be a code the gateway has never heard of.
    assert instructions["qr_string"] is None


def test_a_refused_live_request_is_reported_not_approximated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A gateway refusal must surface as unavailable, never as fake instructions."""

    def fake_urlopen(request: urllib.request.Request, timeout: int = 0) -> None:
        raise urllib.error.HTTPError(
            xendit_module.INVOICE_API_URL,
            400,
            "Bad Request",
            {},  # type: ignore[arg-type]
            io.BytesIO(b'{"error_code":"INVALID_API_KEY"}'),
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    live = XenditProvider(secret=SECRET, mode="live")

    with pytest.raises(ApiError) as caught:
        live.payment_instructions(amount=50_000, method="qris", reference=REFERENCE)

    assert caught.value.code == "DEPENDENCY_UNAVAILABLE"


def test_a_live_invoice_without_a_url_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An instruction with no payment page cannot be paid, so it is not issued."""
    monkeypatch.setattr(
        urllib.request, "urlopen", lambda request, timeout=0: _FakeResponse({"id": "inv_x"})
    )
    live = XenditProvider(secret=SECRET, mode="live")

    with pytest.raises(ApiError):
        live.payment_instructions(amount=50_000, method="qris", reference=REFERENCE)


@pytest.mark.django_db
def test_a_top_up_stores_the_reference_it_gave_the_gateway() -> None:
    """The service and the adapter must agree on one identifier per payment."""
    seen: dict[str, str] = {}

    class RecordingProvider(XenditProvider):
        """An adapter that records the reference it was handed."""

        def payment_instructions(
            self, *, amount: int, method: str, reference: str
        ) -> dict[str, object]:
            seen["reference"] = reference
            return super().payment_instructions(amount=amount, method=method, reference=reference)

    user = make_user()
    top_up = request_top_up(
        user=user,
        amount=50_000,
        payment_method="qris",
        provider=RecordingProvider(secret=SECRET, mode="sandbox"),
    )

    assert top_up.payment.gateway_reference == seen["reference"]


# --- replay protection end to end ------------------------------------------


@pytest.mark.django_db
def test_a_repeated_native_callback_credits_once(provider: XenditProvider) -> None:
    """Two deliveries of the same QR event are one settlement, not two.

    This is the failure an invented event id would have caused: the second
    delivery would look like a new event and credit the wallet again.
    """
    user = make_user()
    top_up = request_top_up(user=user, amount=50_000, payment_method="qris", provider=provider)
    payload = {
        "id": "evt_replay_01",
        "event": "qr.payment",
        "data": {
            "reference_id": top_up.payment.gateway_reference,
            "status": "SUCCEEDED",
            "amount": 50_000,
            "currency": "IDR",
            "created": "2026-10-27T04:00:00Z",
        },
    }
    event = provider.parse_top_up(payload)

    first = handle_top_up(event)
    second = handle_top_up(event)

    assert first.body["settlement"] == "settled"
    assert second.body["status"] == "duplicate"
    top_up.payment.refresh_from_db()
    assert top_up.payment.status == PaymentStatus.PAID


# --- configured bank codes -------------------------------------------------


def test_the_bank_code_list_comes_from_configuration() -> None:
    """Which banks exist is a gateway property, so the serializer reads it."""
    payload = {
        "amount": 100_000,
        "bank_code": "CIMB",
        "account_number": "1234567890",
        "account_holder_name": "Rani Puspita",
    }

    with override_settings(GATEWAY_BANK_CODES=["BCA", "CIMB"]):
        assert WithdrawalRequestSerializer(data=payload).is_valid()

    with override_settings(GATEWAY_BANK_CODES=["BCA"]):
        serializer = WithdrawalRequestSerializer(data=payload)
        assert not serializer.is_valid()
        assert "bank_code" in serializer.errors


@pytest.mark.django_db
def test_the_webhook_view_accepts_the_provider_callback_token(
    client: Client, provider: XenditProvider
) -> None:
    """The header the dashboard sends is the one the view reads.

    Wiring mistakes here are invisible in unit tests: the adapter would accept the
    token, and the endpoint would still refuse every real callback.
    """
    user = make_user()
    top_up = request_top_up(user=user, amount=50_000, payment_method="qris", provider=provider)
    payload = {
        "id": "inv_view_01",
        "external_id": top_up.payment.gateway_reference,
        "status": "PAID",
        "amount": 50_000,
        "currency": "IDR",
        "paid_at": "2026-10-27T04:30:00Z",
    }

    with override_settings(XENDIT_SECRET_KEY=SECRET, XENDIT_WEBHOOK_TOKEN=WEBHOOK_TOKEN):
        response = client.post(
            "/api/payments/webhook",
            data=json.dumps(payload),
            content_type="application/json",
            headers={"x-callback-token": WEBHOOK_TOKEN},
        )

    assert response.status_code == 200
    assert response.json() == {"status": "applied", "settlement": "settled"}
    top_up.payment.refresh_from_db()
    assert top_up.payment.status == PaymentStatus.PAID
