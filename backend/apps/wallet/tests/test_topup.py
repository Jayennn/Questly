"""Top-ups: an invoice credits nothing, and only a callback can.

The tests that matter are the ones a plausible-looking implementation would
fail: crediting on request instead of on settlement, crediting twice when the
gateway retries, trusting the requested amount over the settled one, and leaving
a top-up payable after its invoice expired.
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
from config.errors import ServiceError

PASSWORD = "Password123!"
_SEQUENCE = count(1)

INVOICE = {
    "id": "inv_123",
    "external_id": "topup_abc",
    "status": "PENDING",
    "invoice_url": "https://checkout-staging.xendit.co/web/inv_123",
    "expiry_date": "2030-01-01T00:00:00.000Z",
}


def make_user() -> User:
    index = next(_SEQUENCE)
    return User.objects.create(
        username=f"payer{index}",
        email=f"payer{index}@questly.app",
        phone_number=f"+62812346{index:05d}",
        password=make_password(PASSWORD),
    )


def create(
    user: User, amount: Any = 50000, invoice: dict[str, Any] | None = None
) -> TopUp:
    """Create a top-up with the gateway stubbed, so no HTTP happens."""
    with patch.object(xendit, "create_invoice", return_value=invoice or INVOICE):
        return topup_service.create_top_up(user, amount)


class TopUpCreationTests(TestCase):
    def setUp(self) -> None:
        self.user = make_user()

    def test_creating_a_top_up_does_not_credit_the_wallet(self) -> None:
        """The whole point: an invoice is a request, not a payment."""
        create(self.user)

        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))
        self.assertEqual(LedgerTransaction.objects.count(), 0)

    def test_the_row_records_the_invoice_and_the_page_to_pay_on(self) -> None:
        top_up = create(self.user, 50000)

        self.assertEqual(top_up.status, TopUpStatus.PENDING)
        self.assertEqual(top_up.provider_ref, "inv_123")
        self.assertEqual(top_up.checkout_url, INVOICE["invoice_url"])
        self.assertEqual(top_up.amount, Decimal("50000"))
        self.assertIsNotNone(top_up.expires_at)

    def test_an_amount_below_the_minimum_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            create(self.user, 9999)

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(TopUp.objects.count(), 0)

    def test_an_amount_above_the_maximum_is_refused(self) -> None:
        with self.assertRaises(ServiceError):
            create(self.user, 10_000_001)

        self.assertEqual(TopUp.objects.count(), 0)

    def test_a_fractional_amount_is_refused_rather_than_rounded(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            create(self.user, "50000.5")

        self.assertEqual(caught.exception.status_code, 400)

    def test_zero_and_negative_are_refused(self) -> None:
        for amount in (0, -1, "-50000"):
            with self.subTest(amount=amount), self.assertRaises(ServiceError):
                create(self.user, amount)

        self.assertEqual(TopUp.objects.count(), 0)

    def test_a_non_numeric_amount_is_refused(self) -> None:
        with self.assertRaises(ServiceError):
            create(self.user, "fifty thousand")

    def test_a_missing_amount_is_refused(self) -> None:
        with self.assertRaises(ServiceError):
            create(self.user, None)

    def test_a_gateway_refusal_leaves_a_failed_row_and_no_money(self) -> None:
        """A top-up that never existed must not look like one that might arrive."""
        with (
            patch.object(
                xendit,
                "create_invoice",
                side_effect=ServiceError(
                    "The payment gateway refused the request", 502
                ),
            ),
            self.assertRaises(ServiceError),
        ):
            topup_service.create_top_up(self.user, 50000)

        top_up = TopUp.objects.get(user=self.user)
        self.assertEqual(top_up.status, TopUpStatus.FAILED)
        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))


class SettlementTests(TestCase):
    def setUp(self) -> None:
        self.user = make_user()

    def test_a_paid_callback_credits_the_wallet(self) -> None:
        top_up = create(self.user, 50000)

        topup_service.settle(
            top_up.id,
            paid_amount=50000,
            paid_at="2030-01-01T00:00:00.000Z",
            payment_method="EWALLET",
            payment_channel="OVO",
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
        self.assertEqual(journal.idempotency_key, "top_up:inv_123")

    def test_the_settled_amount_is_what_is_credited(self) -> None:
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
        second_invoice = dict(INVOICE, id="inv_456", external_id="topup_def")
        second = create(self.user, 25000, invoice=second_invoice)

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
                "create_invoice",
                side_effect=ServiceError(
                    "The payment gateway refused the request", 502
                ),
            ),
            self.assertRaises(ServiceError),
        ):
            topup_service.create_top_up(self.user, 50000)
        failed = TopUp.objects.get(user=self.user)

        with self.assertRaises(ServiceError) as caught:
            topup_service.settle(failed.id, paid_amount=50000)

        self.assertEqual(caught.exception.status_code, 409)


class CallbackRoutingTests(TestCase):
    def setUp(self) -> None:
        self.user = make_user()

    def test_a_paid_payload_settles(self) -> None:
        top_up = create(self.user, 50000)

        result = topup_service.apply_callback(
            {
                "id": "inv_123",
                "external_id": "topup_abc",
                "status": "PAID",
                "paid_amount": 50000,
                "paid_at": "2030-01-01T00:00:00.000Z",
                "payment_method": "EWALLET",
                "payment_channel": "OVO",
            }
        )

        self.assertEqual(result.id, top_up.id)
        self.assertEqual(result.status, TopUpStatus.PAID)
        self.assertEqual(result.payment_channel, "OVO")
        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("50000.00"),
        )

    def test_the_row_is_found_by_external_id_when_the_invoice_id_is_absent(
        self,
    ) -> None:
        top_up = create(self.user, 50000)

        result = topup_service.apply_callback(
            {"external_id": top_up.external_id, "status": "PAID", "amount": 50000}
        )

        self.assertEqual(result.status, TopUpStatus.PAID)

    def test_an_unknown_invoice_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            topup_service.apply_callback({"id": "inv_nope", "status": "PAID"})

        self.assertEqual(caught.exception.status_code, 404)

    def test_an_unrecognised_status_is_ignored_rather_than_failing(self) -> None:
        """A status we do not handle should not trigger six retries."""
        create(self.user, 50000)

        result = topup_service.apply_callback({"id": "inv_123", "status": "SETTLING"})

        self.assertEqual(result.status, TopUpStatus.PENDING)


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
            self.api.post("/api/wallet/top-ups/", body, format="json"),
        )

    def test_creating_requires_authentication(self) -> None:
        self.api.force_authenticate(None)

        response = self.post({"amount": 50000})

        self.assertEqual(response.status_code, 401)

    def test_creating_returns_the_page_to_pay_on(self) -> None:
        with patch.object(xendit, "create_invoice", return_value=INVOICE):
            response = self.post({"amount": 50000})

        self.assertEqual(response.status_code, 201)
        data = self.body(response)["data"]
        self.assertEqual(data["status"], "pending")
        self.assertEqual(data["checkout_url"], INVOICE["invoice_url"])
        self.assertEqual(data["amount"], "50000.00")

    def test_an_invalid_amount_answers_400_in_the_error_envelope(self) -> None:
        response = self.post({"amount": 1})

        self.assertEqual(response.status_code, 400)
        body = self.body(response)
        self.assertFalse(body["success"])
        self.assertIn("minimum", body["message"])

    def test_a_top_up_can_be_read_back_by_its_owner(self) -> None:
        top_up = create(self.user, 50000)

        response = cast(HttpResponse, self.api.get(f"/api/wallet/top-ups/{top_up.id}/"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.body(response)["data"]["id"], str(top_up.id))

    def test_someone_elses_top_up_is_not_found(self) -> None:
        other = make_user()
        top_up = create(other, 50000)

        response = cast(HttpResponse, self.api.get(f"/api/wallet/top-ups/{top_up.id}/"))

        self.assertEqual(response.status_code, 404)


@override_settings(XENDIT_WEBHOOK_TOKEN="secret-token")
class WebhookEndpointTests(TestCase):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user()
        self.top_up = create(self.user, 50000)

    def payload(self, **overrides: Any) -> dict[str, Any]:
        body: dict[str, Any] = {
            "id": "inv_123",
            "external_id": "topup_abc",
            "status": "PAID",
            "paid_amount": 50000,
            "paid_at": "2030-01-01T00:00:00.000Z",
        }
        body.update(overrides)
        return body

    def post(
        self, body: dict[str, Any], token: str | None = "secret-token"
    ) -> HttpResponse:
        headers: dict[str, Any] = {}
        if token is not None:
            headers["HTTP_X_CALLBACK_TOKEN"] = token
        return cast(
            HttpResponse,
            self.api.post(
                "/api/wallet/top-ups/webhook/", body, format="json", **headers
            ),
        )

    def test_the_webhook_needs_no_account(self) -> None:
        """The caller is the gateway, which has no user here."""
        response = self.post(self.payload())

        self.assertEqual(response.status_code, 200)

    def test_a_missing_token_is_refused(self) -> None:
        response = self.post(self.payload(), token=None)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))

    def test_a_wrong_token_is_refused(self) -> None:
        response = self.post(self.payload(), token="not-the-token")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))

    def test_a_verified_callback_credits(self) -> None:
        response = self.post(self.payload())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("50000.00"),
        )

    def test_a_retried_callback_is_accepted_and_credits_once(self) -> None:
        for _ in range(6):
            response = self.post(self.payload())
            self.assertEqual(response.status_code, 200)

        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("50000.00"),
        )

    def test_an_unknown_invoice_is_refused(self) -> None:
        response = self.post(self.payload(id="inv_unknown", external_id="topup_nope"))

        self.assertEqual(response.status_code, 404)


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

    def test_an_incomplete_invoice_response_is_refused(self) -> None:
        with (
            patch.object(xendit, "_post", return_value={"id": "inv_1"}),
            self.assertRaises(ServiceError) as caught,
        ):
            xendit.create_invoice(external_id="x", amount=10000, description="d")

        self.assertEqual(caught.exception.status_code, 502)

    def test_reconciling_without_a_key_is_refused_rather_than_guessing(self) -> None:
        with self.settings(XENDIT_SECRET_KEY=""), self.assertRaises(CommandError):
            call_command("reconcile_top_ups", stdout=StringIO())

    def test_the_invoice_carries_our_expiry_and_currency(self) -> None:
        captured: dict[str, Any] = {}

        def fake_post(path: str, payload: dict[str, Any]) -> dict[str, Any]:
            captured.update(payload)
            return dict(INVOICE)

        with patch.object(xendit, "_post", side_effect=fake_post):
            xendit.create_invoice(
                external_id="topup_x", amount=Decimal("50000"), description="d"
            )

        self.assertEqual(captured["amount"], 50000)
        self.assertEqual(captured["currency"], "IDR")
        self.assertEqual(captured["external_id"], "topup_x")
        self.assertIn("invoice_duration", captured)


@override_settings(XENDIT_SECRET_KEY="xnd_development_test_key")
class ReconcileTests(TestCase):
    """The sweep that catches a payment whose webhook never arrived.

    The key is supplied here rather than read from the environment: a suite that
    only passes where a developer happens to have a `.env` is not a suite.
    """

    def setUp(self) -> None:
        self.user = make_user()

    def test_a_paid_invoice_at_the_gateway_is_settled(self) -> None:
        top_up = create(self.user, 50000)

        with patch.object(
            xendit,
            "fetch_invoice",
            return_value={"status": "PAID", "paid_amount": 50000, "paid_at": None},
        ):
            call_command("reconcile_top_ups", stdout=StringIO())

        top_up.refresh_from_db()
        self.assertEqual(top_up.status, TopUpStatus.PAID)
        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("50000.00"),
        )

    def test_an_invoice_still_pending_is_left_alone(self) -> None:
        top_up = create(self.user, 50000)

        with patch.object(xendit, "fetch_invoice", return_value={"status": "PENDING"}):
            call_command("reconcile_top_ups", stdout=StringIO())

        top_up.refresh_from_db()
        self.assertEqual(top_up.status, TopUpStatus.PENDING)
        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))

    def test_running_twice_credits_once(self) -> None:
        """The sweep and a late webhook can race; the key makes that harmless."""
        create(self.user, 50000)
        paid = {"status": "PAID", "paid_amount": 50000}

        with patch.object(xendit, "fetch_invoice", return_value=paid):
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
            xendit,
            "fetch_invoice",
            return_value={"status": "PAID", "paid_amount": 50000},
        ):
            call_command("reconcile_top_ups", "--dry-run", stdout=StringIO())

        top_up.refresh_from_db()
        self.assertEqual(top_up.status, TopUpStatus.PENDING)
        self.assertEqual(LedgerTransaction.objects.count(), 0)

    def test_one_unreachable_invoice_does_not_stop_the_sweep(self) -> None:
        first = create(self.user, 50000)
        second = create(self.user, 25000, invoice=dict(INVOICE, id="inv_456"))

        def fetch(invoice_id: str) -> dict[str, Any]:
            if invoice_id == "inv_123":
                raise ServiceError("The payment gateway is unreachable", 503)
            return {"status": "PAID", "paid_amount": 25000}

        with patch.object(xendit, "fetch_invoice", side_effect=fetch):
            call_command("reconcile_top_ups", stdout=StringIO(), stderr=StringIO())

        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.status, TopUpStatus.PENDING)
        self.assertEqual(second.status, TopUpStatus.PAID)

    def test_an_expired_invoice_closes_the_row(self) -> None:
        """The expiry callback is as losable as the paid one."""
        top_up = create(self.user, 50000)

        with patch.object(xendit, "fetch_invoice", return_value={"status": "EXPIRED"}):
            call_command("reconcile_top_ups", stdout=StringIO())

        top_up.refresh_from_db()
        self.assertEqual(top_up.status, TopUpStatus.EXPIRED)
        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))
