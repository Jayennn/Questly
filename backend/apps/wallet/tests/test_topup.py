"""Top-ups: issuing a QR credits nothing, and only the gateway can settle it.

The tests that matter are the ones a plausible-looking implementation would
fail: crediting on request instead of on settlement, crediting twice when the
gateway retries, trusting the requested amount over the captured one, showing a
scannable code for a top-up that already ended, and leaving a top-up payable
after its code expired.
"""

import base64
import json
from decimal import Decimal
from io import StringIO
from itertools import count
from typing import Any, cast
from unittest.mock import patch

from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.core.management.base import CommandError
from django.http import HttpResponse
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.users.models import User
from apps.wallet.enums import EventType, TopUpStatus
from apps.wallet.models import LedgerTransaction, TopUp
from apps.wallet.services import account_for, balance_for, xendit
from apps.wallet.services import topup as topup_service
from config.errors import ErrorCode, ServiceError

PASSWORD = "Password123!"
_SEQUENCE = count(1)

QR_PAYLOAD = (
    "00020101021226670016COM.QUESTLY.WWW011893600000000000000215200000000000"
    "0003030IDN5204599953033605405500005802ID5910QUESTLY6013JAKARTA SELATAN6304"
    "ABCD"
)

# What Xendit answers when a QRIS payment request is created.
PAYMENT_REQUEST = {
    "payment_request_id": "pr-123",
    "reference_id": "topup_abc",
    "status": "REQUIRES_ACTION",
    "channel_code": "QRIS",
    "request_amount": 50000,
    "type": "PAY",
    "channel_properties": {"expires_at": "2030-01-01T00:00:00Z"},
    "actions": [
        {
            "type": "PRESENT_TO_CUSTOMER",
            "descriptor": "QR_STRING",
            "value": QR_PAYLOAD,
        }
    ],
}


def make_user() -> User:
    index = next(_SEQUENCE)
    return User.objects.create(
        username=f"payer{index}",
        email=f"payer{index}@questly.app",
        phone_number=f"+62812346{index:05d}",
        password=make_password(PASSWORD),
        is_email_verified=True,
    )


def create(
    user: User,
    amount: Any = 50000,
    request: dict[str, Any] | None = None,
) -> TopUp:
    """Create a top-up with the gateway stubbed, so no HTTP happens."""
    with patch.object(
        xendit, "create_qris_payment", return_value=request or PAYMENT_REQUEST
    ):
        return topup_service.create_top_up(user, amount)


def callback(**overrides: Any) -> dict[str, Any]:
    """A v3 payment webhook, shaped like the one Xendit actually sends."""
    data: dict[str, Any] = {
        "payment_id": "py-123",
        "payment_request_id": "pr-123",
        "reference_id": "topup_abc",
        "status": "SUCCEEDED",
        "channel_code": "QRIS",
        "type": "PAY",
        "request_amount": 50000,
        "captures": [
            {
                "capture_id": "cptr-123",
                "capture_amount": 50000,
                "capture_timestamp": "2030-01-01T00:00:00Z",
            }
        ],
        "updated": "2030-01-01T00:00:00Z",
    }
    data.update(overrides)
    return {"event": "payment.succeeded", "data": data}


class TopUpCreationTests(TestCase):
    def setUp(self) -> None:
        self.user = make_user()

    def test_issuing_a_code_does_not_credit_the_wallet(self) -> None:
        """The whole point: a QR is a request, not a payment."""
        create(self.user)

        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))
        self.assertEqual(LedgerTransaction.objects.count(), 0)

    def test_the_row_records_the_code_and_when_it_stops_working(self) -> None:
        top_up = create(self.user, 50000)

        self.assertEqual(top_up.status, TopUpStatus.PENDING)
        self.assertEqual(top_up.provider_ref, "pr-123")
        self.assertEqual(top_up.qr_string, QR_PAYLOAD)
        self.assertEqual(top_up.channel_code, "QRIS")
        self.assertEqual(top_up.amount, Decimal("50000"))
        self.assertIsNotNone(top_up.expires_at)

    def test_an_amount_below_the_minimum_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            create(self.user, 9999)

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.TOP_UP_BELOW_MINIMUM)
        self.assertEqual(TopUp.objects.count(), 0)

    def test_an_amount_above_the_maximum_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            create(self.user, 10_000_001)

        self.assertEqual(caught.exception.code, ErrorCode.TOP_UP_ABOVE_MAXIMUM)
        self.assertEqual(TopUp.objects.count(), 0)

    def test_a_fractional_amount_is_refused_rather_than_rounded(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            create(self.user, "50000.5")

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.AMOUNT_NOT_WHOLE)

    def test_zero_and_negative_are_refused(self) -> None:
        for amount in (0, -1, "-50000"):
            with (
                self.subTest(amount=amount),
                self.assertRaises(ServiceError) as caught,
            ):
                create(self.user, amount)

            self.assertEqual(caught.exception.code, ErrorCode.AMOUNT_MUST_BE_POSITIVE)

        self.assertEqual(TopUp.objects.count(), 0)

    def test_a_non_numeric_amount_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            create(self.user, "fifty thousand")

        self.assertEqual(caught.exception.code, ErrorCode.AMOUNT_INVALID)

    def test_a_missing_amount_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            create(self.user, None)

        self.assertEqual(caught.exception.code, ErrorCode.AMOUNT_INVALID)

    def test_a_gateway_refusal_leaves_a_failed_row_and_no_money(self) -> None:
        """A top-up that never existed must not look like one that might arrive."""
        with (
            patch.object(
                xendit,
                "create_qris_payment",
                side_effect=ServiceError(
                    "The payment gateway refused the request",
                    502,
                    code=ErrorCode.PAYMENT_GATEWAY_REJECTED,
                ),
            ),
            self.assertRaises(ServiceError),
        ):
            topup_service.create_top_up(self.user, 50000)

        top_up = TopUp.objects.get(user=self.user)
        self.assertEqual(top_up.status, TopUpStatus.FAILED)
        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))

    def test_a_response_without_a_qr_is_refused(self) -> None:
        """A row we cannot show is a row the user would stare at forever.

        The gateway is stubbed at the HTTP boundary rather than at
        `create_qris_payment`, so the check that rejects the response actually
        runs: stubbing the function under test would assert nothing.
        """
        no_qr = dict(PAYMENT_REQUEST, actions=[])

        with (
            patch.object(xendit, "_request", return_value=no_qr),
            self.assertRaises(ServiceError) as caught,
        ):
            topup_service.create_top_up(self.user, 50000)

        self.assertEqual(caught.exception.status_code, 502)
        self.assertEqual(
            caught.exception.code, ErrorCode.PAYMENT_GATEWAY_INVALID_RESPONSE
        )


class SettlementTests(TestCase):
    def setUp(self) -> None:
        self.user = make_user()

    def test_a_succeeded_callback_credits_the_wallet(self) -> None:
        top_up = create(self.user, 50000)

        topup_service.settle(
            top_up.id,
            paid_amount=50000,
            paid_at="2030-01-01T00:00:00.000Z",
            payment_method="PAY",
            payment_channel="QRIS",
        )

        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("50000.00"),
        )

    def test_the_credit_is_a_top_up_event_linked_to_the_row(self) -> None:
        top_up = create(self.user, 50000)
        topup_service.settle(top_up.id, paid_amount=50000)

        journal = LedgerTransaction.objects.get(event_type=EventType.TOP_UP)
        self.assertEqual(journal.reference_type, "top_up")
        self.assertEqual(journal.reference_id, top_up.id)
        self.assertEqual(journal.idempotency_key, "top_up:pr-123")

    def test_the_captured_amount_is_what_is_credited(self) -> None:
        """The gateway knows what arrived; the row only knows what was asked for."""
        top_up = create(self.user, 50000)

        topup_service.settle(top_up.id, paid_amount=47500)

        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("47500.00"),
        )
        top_up.refresh_from_db()
        self.assertEqual(top_up.paid_amount, Decimal("47500"))

    def test_a_duplicate_callback_credits_once(self) -> None:
        """Xendit retries a webhook up to six times; the balance must not notice."""
        top_up = create(self.user, 50000)

        for _ in range(6):
            topup_service.settle(top_up.id, paid_amount=50000)

        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("50000.00"),
        )
        self.assertEqual(LedgerTransaction.objects.count(), 1)

    def test_a_second_distinct_top_up_credits_again(self) -> None:
        first = create(self.user, 50000)
        second = create(
            self.user,
            25000,
            request=dict(
                PAYMENT_REQUEST,
                payment_request_id="pr-456",
                reference_id="topup_def",
            ),
        )

        topup_service.settle(first.id, paid_amount=50000)
        topup_service.settle(second.id, paid_amount=25000)

        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("75000.00"),
        )

    def test_an_expiry_callback_closes_the_row_without_crediting(self) -> None:
        top_up = create(self.user, 50000)

        topup_service.expire(top_up.id)

        top_up.refresh_from_db()
        self.assertEqual(top_up.status, TopUpStatus.EXPIRED)
        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))

    def test_a_payment_after_expiry_still_credits(self) -> None:
        """The money arrived. Refusing it would keep a user's money for nothing."""
        top_up = create(self.user, 50000)
        topup_service.expire(top_up.id)

        topup_service.settle(top_up.id, paid_amount=50000)

        top_up.refresh_from_db()
        self.assertEqual(top_up.status, TopUpStatus.PAID)
        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("50000.00"),
        )

    def test_a_late_expiry_does_not_undo_a_settlement(self) -> None:
        top_up = create(self.user, 50000)
        topup_service.settle(top_up.id, paid_amount=50000)

        topup_service.expire(top_up.id)

        top_up.refresh_from_db()
        self.assertEqual(top_up.status, TopUpStatus.PAID)
        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("50000.00"),
        )

    def test_a_failed_row_cannot_be_settled(self) -> None:
        with (
            patch.object(
                xendit,
                "create_qris_payment",
                side_effect=ServiceError(
                    "The payment gateway refused the request",
                    502,
                    code=ErrorCode.PAYMENT_GATEWAY_REJECTED,
                ),
            ),
            self.assertRaises(ServiceError),
        ):
            topup_service.create_top_up(self.user, 50000)
        failed = TopUp.objects.get(user=self.user)

        with self.assertRaises(ServiceError) as caught:
            topup_service.settle(failed.id, paid_amount=50000)

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.TOP_UP_NOT_PAYABLE)


class CallbackRoutingTests(TestCase):
    def setUp(self) -> None:
        self.user = make_user()

    def test_a_succeeded_payload_settles(self) -> None:
        top_up = create(self.user, 50000)

        result = topup_service.apply_callback(callback())

        self.assertEqual(result.id, top_up.id)
        self.assertEqual(result.status, TopUpStatus.PAID)
        self.assertEqual(result.payment_channel, "QRIS")
        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("50000.00"),
        )

    def test_the_captured_amount_wins_over_the_requested_one(self) -> None:
        create(self.user, 50000)
        payload = callback(
            captures=[{"capture_amount": 49000, "capture_timestamp": None}]
        )

        topup_service.apply_callback(payload)

        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("49000.00"),
        )

    def test_the_row_is_found_by_reference_id_when_the_request_id_is_absent(
        self,
    ) -> None:
        top_up = create(self.user, 50000)
        payload = callback(payment_request_id=None, reference_id=top_up.external_id)

        result = topup_service.apply_callback(payload)

        self.assertEqual(result.status, TopUpStatus.PAID)

    def test_an_unknown_payment_request_is_refused(self) -> None:
        create(self.user, 50000)

        with self.assertRaises(ServiceError) as caught:
            topup_service.apply_callback(
                callback(payment_request_id="pr-nope", reference_id="topup_nope")
            )

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.TOP_UP_NOT_FOUND)

    def test_a_payload_without_a_data_object_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            topup_service.apply_callback({"event": "payment.succeeded"})

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.WEBHOOK_PAYLOAD_INVALID)

    def test_an_unrecognised_status_is_ignored_rather_than_failing(self) -> None:
        """A status we do not handle should not trigger six retries."""
        create(self.user, 50000)

        result = topup_service.apply_callback(callback(status="AWAITING_CAPTURE"))

        self.assertEqual(result.status, TopUpStatus.PENDING)

    def test_a_failed_payment_closes_the_row(self) -> None:
        top_up = create(self.user, 50000)

        topup_service.apply_callback(callback(status="FAILED"))

        top_up.refresh_from_db()
        self.assertEqual(top_up.status, TopUpStatus.EXPIRED)
        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))


class TopUpEndpointTests(TestCase):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user()
        self.api.force_authenticate(self.user)

    def body(self, response: HttpResponse) -> dict[str, Any]:
        return cast(dict[str, Any], json.loads(response.content))

    def post(self, body: dict[str, Any]) -> HttpResponse:
        return cast(
            HttpResponse,
            self.api.post("/api/v1/wallet/top-ups/", body, format="json"),
        )

    def test_creating_requires_authentication(self) -> None:
        self.api.force_authenticate(None)

        response = self.post({"amount": 50000})

        self.assertEqual(response.status_code, 401)

    def test_creating_returns_a_drawable_qr(self) -> None:
        with patch.object(xendit, "create_qris_payment", return_value=PAYMENT_REQUEST):
            response = self.post({"amount": 50000})

        self.assertEqual(response.status_code, 201)
        data = self.body(response)["data"]
        self.assertEqual(data["status"], "pending")
        self.assertEqual(data["channel_code"], "QRIS")
        self.assertEqual(data["qr_string"], QR_PAYLOAD)
        self.assertTrue(data["qr_image"].startswith("data:image/png;base64,"))
        self.assertEqual(data["amount"], "50000.00")

    def test_sandbox_codes_are_marked_unscannable(self) -> None:
        """The payload is a placeholder there, so the client must not say "scan it"."""
        top_up = create(self.user, 50000)
        response = cast(
            HttpResponse, self.api.get(f"/api/v1/wallet/top-ups/{top_up.id}/")
        )

        self.assertFalse(self.body(response)["data"]["scannable"])

    def test_the_rendered_image_is_a_real_png(self) -> None:
        """A data URI that does not decode is an image the app cannot draw."""
        top_up = create(self.user, 50000)
        response = cast(
            HttpResponse, self.api.get(f"/api/v1/wallet/top-ups/{top_up.id}/")
        )
        uri = self.body(response)["data"]["qr_image"]

        raw = base64.b64decode(uri.split(",", 1)[1])

        self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))

    def test_a_settled_top_up_withholds_the_code(self) -> None:
        """A scannable code for a paid top-up invites a second payment."""
        top_up = create(self.user, 50000)
        topup_service.settle(top_up.id, paid_amount=50000)

        response = cast(
            HttpResponse, self.api.get(f"/api/v1/wallet/top-ups/{top_up.id}/")
        )
        data = self.body(response)["data"]

        self.assertEqual(data["status"], "paid")
        self.assertIsNone(data["qr_string"])
        self.assertIsNone(data["qr_image"])

    def test_an_invalid_amount_answers_400_in_the_error_envelope(self) -> None:
        response = self.post({"amount": 1})

        self.assertEqual(response.status_code, 400)
        body = self.body(response)
        self.assertIn("error", body)
        self.assertEqual(body["error"]["code"], ErrorCode.TOP_UP_BELOW_MINIMUM)
        self.assertIn("minimum", body["error"]["message"])

    def test_a_top_up_can_be_read_back_by_its_owner(self) -> None:
        top_up = create(self.user, 50000)

        response = cast(
            HttpResponse, self.api.get(f"/api/v1/wallet/top-ups/{top_up.id}/")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.body(response)["data"]["id"], str(top_up.id))

    def test_someone_elses_top_up_is_not_found(self) -> None:
        other = make_user()
        top_up = create(other, 50000)

        response = cast(
            HttpResponse, self.api.get(f"/api/v1/wallet/top-ups/{top_up.id}/")
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.TOP_UP_NOT_FOUND
        )

    @override_settings(XENDIT_MODE="live")
    def test_a_live_code_is_marked_scannable(self) -> None:
        top_up = create(self.user, 50000)
        response = cast(
            HttpResponse, self.api.get(f"/api/v1/wallet/top-ups/{top_up.id}/")
        )

        self.assertTrue(self.body(response)["data"]["scannable"])

    def test_a_settled_code_is_not_marked_scannable(self) -> None:
        """Withheld beats scannable: there is no code left to scan."""
        top_up = create(self.user, 50000)
        topup_service.settle(top_up.id, paid_amount=50000)

        response = cast(
            HttpResponse, self.api.get(f"/api/v1/wallet/top-ups/{top_up.id}/")
        )

        self.assertFalse(self.body(response)["data"]["scannable"])


@override_settings(XENDIT_WEBHOOK_TOKEN="secret-token")
class WebhookEndpointTests(TestCase):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user()
        self.top_up = create(self.user, 50000)

    def post(
        self, body: dict[str, Any], token: str | None = "secret-token"
    ) -> HttpResponse:
        headers: dict[str, Any] = {}
        if token is not None:
            headers["HTTP_X_CALLBACK_TOKEN"] = token
        return cast(
            HttpResponse,
            self.api.post(
                "/api/v1/wallet/top-ups/webhook/", body, format="json", **headers
            ),
        )

    def test_the_webhook_needs_no_account(self) -> None:
        """The caller is the gateway, which has no user here."""
        response = self.post(callback())

        self.assertEqual(response.status_code, 200)

    def test_a_missing_token_is_refused(self) -> None:
        response = self.post(callback(), token=None)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))

    def test_a_wrong_token_is_refused(self) -> None:
        response = self.post(callback(), token="not-the-token")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))

    def test_a_verified_callback_credits(self) -> None:
        response = self.post(callback())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("50000.00"),
        )

    def test_a_retried_callback_is_accepted_and_credits_once(self) -> None:
        for _ in range(6):
            response = self.post(callback())
            self.assertEqual(response.status_code, 200)

        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("50000.00"),
        )

    def test_an_unknown_payment_request_is_refused(self) -> None:
        response = self.post(
            callback(payment_request_id="pr-unknown", reference_id="topup_nope")
        )

        self.assertEqual(response.status_code, 404)
        body = json.loads(response.content)
        self.assertEqual(body["error"]["code"], ErrorCode.TOP_UP_NOT_FOUND)


@override_settings(
    XENDIT_WEBHOOK_TOKEN="secret-token",
    XENDIT_SECRET_KEY="xnd_development_test_key",
)
class XenditAdapterTests(TestCase):
    def test_the_authorization_header_is_basic_with_the_secret_as_username(
        self,
    ) -> None:
        header = xendit._authorization()

        self.assertTrue(header.startswith("Basic "))
        decoded = base64.b64decode(header[6:]).decode()
        self.assertTrue(decoded.startswith("xnd_development_"))
        self.assertTrue(decoded.endswith(":"))

    def test_a_callback_without_the_configured_token_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            xendit.verify_callback({"x-callback-token": "wrong"})

        self.assertEqual(caught.exception.status_code, 401)
        self.assertEqual(caught.exception.code, ErrorCode.WEBHOOK_TOKEN_INVALID)

    def test_a_missing_webhook_token_fails_closed(self) -> None:
        """An endpoint that accepts unverified callbacks when unconfigured is
        worse than one that is down."""
        with (
            self.settings(XENDIT_WEBHOOK_TOKEN=""),
            self.assertLogs("apps.wallet.services.xendit", level="ERROR"),
            self.assertRaises(ServiceError) as caught,
        ):
            xendit.verify_callback({"x-callback-token": ""})

        self.assertEqual(caught.exception.status_code, 503)
        self.assertEqual(
            caught.exception.code, ErrorCode.PAYMENT_GATEWAY_NOT_CONFIGURED
        )

    def test_an_incomplete_payment_request_is_refused(self) -> None:
        with (
            patch.object(xendit, "_request", return_value={"reference_id": "x"}),
            self.assertRaises(ServiceError) as caught,
        ):
            xendit.create_qris_payment(
                reference_id="x", amount=10000, expires_at="2030-01-01T00:00:00Z"
            )

        self.assertEqual(caught.exception.status_code, 502)
        self.assertEqual(
            caught.exception.code, ErrorCode.PAYMENT_GATEWAY_INVALID_RESPONSE
        )

    def test_the_payload_names_qris_and_carries_our_expiry(self) -> None:
        captured: dict[str, Any] = {}

        def fake_request(method: str, path: str, payload: Any = None) -> dict[str, Any]:
            captured.update(payload)
            return dict(PAYMENT_REQUEST)

        with patch.object(xendit, "_request", side_effect=fake_request):
            xendit.create_qris_payment(
                reference_id="topup_x",
                amount=Decimal("50000"),
                expires_at="2030-01-01T00:00:00Z",
            )

        self.assertEqual(captured["request_amount"], 50000)
        self.assertEqual(captured["currency"], "IDR")
        self.assertEqual(captured["country"], "ID")
        self.assertEqual(captured["channel_code"], "QRIS")
        self.assertEqual(captured["reference_id"], "topup_x")
        self.assertEqual(
            captured["channel_properties"]["expires_at"], "2030-01-01T00:00:00Z"
        )

    def test_the_qr_payload_is_read_by_descriptor(self) -> None:
        """Reading by descriptor means a new channel does not require guessing."""
        request = {
            "actions": [
                {"descriptor": "VIRTUAL_ACCOUNT_NUMBER", "value": "8888"},
                {"descriptor": "QR_STRING", "value": QR_PAYLOAD},
            ]
        }

        self.assertEqual(xendit.qr_string_from(request), QR_PAYLOAD)

    def test_a_request_with_no_qr_action_yields_nothing(self) -> None:
        self.assertEqual(xendit.qr_string_from({"actions": []}), "")

    def test_simulating_outside_test_mode_is_refused(self) -> None:
        with (
            self.settings(XENDIT_MODE="live"),
            self.assertRaises(ServiceError) as caught,
        ):
            xendit.simulate_payment("pr-123", 50000)

        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(caught.exception.code, ErrorCode.SIMULATION_DISABLED)


class SimulateEndpointTests(TestCase):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user()
        self.api.force_authenticate(self.user)

    def simulate(self, top_up: TopUp) -> HttpResponse:
        return cast(
            HttpResponse,
            self.api.post(f"/api/v1/wallet/top-ups/{top_up.id}/simulate/"),
        )

    def test_simulating_settles_the_top_up_and_credits_it(self) -> None:
        """One tap must finish the transaction: a demo cannot need a CLI run."""
        top_up = create(self.user, 50000)

        with (
            patch.object(
                xendit, "simulate_payment", return_value={"status": "PENDING"}
            ),
            patch.object(
                xendit,
                "fetch_payment_request",
                return_value={
                    "status": "SUCCEEDED",
                    "request_amount": 50000,
                    "captures": [{"capture_amount": 50000, "capture_timestamp": None}],
                    "type": "PAY",
                    "channel_code": "QRIS",
                },
            ),
        ):
            response = self.simulate(top_up)

        self.assertEqual(response.status_code, 200)
        top_up.refresh_from_db()
        self.assertEqual(top_up.status, TopUpStatus.PAID)
        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("50000.00"),
        )

    def test_a_simulation_that_has_not_settled_stays_pending(self) -> None:
        """Bounded waiting: the sweep finishes anything the gateway is slow on."""
        top_up = create(self.user, 50000)

        with (
            patch.object(
                xendit, "simulate_payment", return_value={"status": "PENDING"}
            ),
            patch.object(
                xendit,
                "fetch_payment_request",
                return_value={"status": "PENDING"},
            ),
        ):
            response = self.simulate(top_up)

        self.assertEqual(response.status_code, 200)
        top_up.refresh_from_db()
        self.assertEqual(top_up.status, TopUpStatus.PENDING)
        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))

    def test_live_mode_does_not_expose_the_endpoint(self) -> None:
        """A money-creating route should not be discoverable by probing."""
        top_up = create(self.user, 50000)

        with self.settings(XENDIT_MODE="live"):
            response = self.simulate(top_up)

        self.assertEqual(response.status_code, 404)
        body = json.loads(response.content)
        self.assertEqual(body["error"]["code"], ErrorCode.RESOURCE_NOT_FOUND)

    def test_a_settled_top_up_cannot_be_simulated_again(self) -> None:
        top_up = create(self.user, 50000)
        topup_service.settle(top_up.id, paid_amount=50000)

        with patch.object(xendit, "simulate_payment", return_value={}):
            response = self.simulate(top_up)

        self.assertEqual(response.status_code, 409)
        body = json.loads(response.content)
        self.assertEqual(body["error"]["code"], ErrorCode.TOP_UP_NOT_PAYABLE)

    def test_someone_elses_top_up_is_not_found(self) -> None:
        other = make_user()
        top_up = create(other, 50000)

        with patch.object(xendit, "simulate_payment", return_value={}):
            response = self.simulate(top_up)

        self.assertEqual(response.status_code, 404)
        body = json.loads(response.content)
        self.assertEqual(body["error"]["code"], ErrorCode.TOP_UP_NOT_FOUND)

    def test_simulating_requires_authentication(self) -> None:
        top_up = create(self.user, 50000)
        self.api.force_authenticate(None)

        self.assertEqual(self.simulate(top_up).status_code, 401)


@override_settings(XENDIT_SECRET_KEY="xnd_development_test_key")
class ReconcileTests(TestCase):
    """The sweep that catches a payment whose webhook never arrived.

    The key is supplied here rather than read from the environment: a suite that
    only passes where a developer happens to have a `.env` is not a suite.
    """

    def setUp(self) -> None:
        self.user = make_user()

    def succeeded(self, **overrides: Any) -> dict[str, Any]:
        body = dict(PAYMENT_REQUEST, status="SUCCEEDED", actions=[])
        body.update(overrides)
        return body

    def test_a_succeeded_request_at_the_gateway_is_settled(self) -> None:
        top_up = create(self.user, 50000)

        with patch.object(
            xendit, "fetch_payment_request", return_value=self.succeeded()
        ):
            call_command("reconcile_top_ups", stdout=StringIO())

        top_up.refresh_from_db()
        self.assertEqual(top_up.status, TopUpStatus.PAID)
        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("50000.00"),
        )

    def test_a_request_still_awaiting_action_is_left_alone(self) -> None:
        top_up = create(self.user, 50000)

        with patch.object(
            xendit, "fetch_payment_request", return_value=dict(PAYMENT_REQUEST)
        ):
            call_command("reconcile_top_ups", stdout=StringIO())

        top_up.refresh_from_db()
        self.assertEqual(top_up.status, TopUpStatus.PENDING)
        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))

    def test_running_twice_credits_once(self) -> None:
        """The sweep and a late webhook can race; the key makes that harmless."""
        create(self.user, 50000)

        with patch.object(
            xendit, "fetch_payment_request", return_value=self.succeeded()
        ):
            call_command("reconcile_top_ups", stdout=StringIO())
            call_command("reconcile_top_ups", stdout=StringIO())

        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("50000.00"),
        )
        self.assertEqual(LedgerTransaction.objects.count(), 1)

    def test_a_dry_run_settles_nothing(self) -> None:
        top_up = create(self.user, 50000)

        with patch.object(
            xendit, "fetch_payment_request", return_value=self.succeeded()
        ):
            call_command("reconcile_top_ups", "--dry-run", stdout=StringIO())

        top_up.refresh_from_db()
        self.assertEqual(top_up.status, TopUpStatus.PENDING)
        self.assertEqual(LedgerTransaction.objects.count(), 0)

    def test_one_unreachable_request_does_not_stop_the_sweep(self) -> None:
        first = create(self.user, 50000)
        second = create(
            self.user,
            25000,
            request=dict(PAYMENT_REQUEST, payment_request_id="pr-456"),
        )

        def fetch(payment_request_id: str) -> dict[str, Any]:
            if payment_request_id == "pr-123":
                raise ServiceError(
                    "The payment gateway is unreachable",
                    503,
                    code=ErrorCode.PAYMENT_GATEWAY_UNREACHABLE,
                )
            return self.succeeded(payment_request_id="pr-456", request_amount=25000)

        with patch.object(xendit, "fetch_payment_request", side_effect=fetch):
            call_command("reconcile_top_ups", stdout=StringIO(), stderr=StringIO())

        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.status, TopUpStatus.PENDING)
        self.assertEqual(second.status, TopUpStatus.PAID)

    def test_an_expired_request_closes_the_row(self) -> None:
        """The expiry callback is as losable as the paid one."""
        top_up = create(self.user, 50000)

        with patch.object(
            xendit, "fetch_payment_request", return_value={"status": "EXPIRED"}
        ):
            call_command("reconcile_top_ups", stdout=StringIO())

        top_up.refresh_from_db()
        self.assertEqual(top_up.status, TopUpStatus.EXPIRED)
        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))

    def test_reconciling_without_a_key_is_refused_rather_than_guessing(self) -> None:
        with self.settings(XENDIT_SECRET_KEY=""), self.assertRaises(CommandError):
            call_command("reconcile_top_ups", stdout=StringIO())
