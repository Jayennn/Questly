"""Withdrawals: the funds are committed before the gateway is asked.

The tests that matter are the ones a plausible-looking implementation would fail:
a payout requested before the money was reserved, an unverified account sending
money out, a destination whose name does not match the verified identity, a
failed payout that does not give the money back, a double callback that credits
twice, and a fee that is kept when the transfer never happened.
"""

import json
from decimal import Decimal
from io import StringIO
from itertools import count
from typing import Any, cast
from unittest.mock import patch

from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.http import HttpResponse
from django.test import override_settings
from rest_framework.test import APIClient

from apps.users.enums import VerificationDecision, VerificationStatus
from apps.users.models import User, VerificationSubmission
from apps.wallet.enums import EventType, NameCheckedBy, WithdrawalStatus
from apps.wallet.models import BankAccount, LedgerTransaction, Withdrawal
from apps.wallet.services import (
    account_for,
    balance_for,
    credit,
    global_sum,
    held_balance,
    xendit,
)
from apps.wallet.services import withdrawals as withdrawal_service
from config.errors import ErrorCode, ServiceError
from config.testing import ThrottleIsolatedTestCase

PASSWORD = "Password123!"
_SEQUENCE = count(1)

LEGAL_NAME = "Budi Santoso"

PAYOUT = {
    "payout_id": "po-123",
    "id": "po-123",
    "status": "ACCEPTED",
    "reference_id": "withdrawal_abc",
}


def make_user(
    *,
    verified: bool = True,
    legal_name: str | None = LEGAL_NAME,
) -> User:
    index = next(_SEQUENCE)
    user = User.objects.create(
        username=f"payee{index}",
        email=f"payee{index}@questly.app",
        phone_number=f"+62812349{index:05d}",
        password=make_password(PASSWORD),
        verification_status=(
            VerificationStatus.VERIFIED if verified else VerificationStatus.UNVERIFIED
        ),
    )
    if verified and legal_name is not None:
        # A verified account is one with an approved identity on file: that is
        # where the name a payout must match comes from.
        VerificationSubmission.objects.create(
            user=user,
            legal_name=legal_name,
            id_number="3201234567890123",
            status=VerificationDecision.APPROVED,
        )
    return user


def fund(user: User, amount: str = "1000000") -> None:
    credit(user, Decimal(amount), idempotency_key=f"top_up:test:{user.id}")


def make_bank_account(
    user: User,
    *,
    bank_code: str = "BCA",
    account_number: str = "1234567890",
    holder: str = LEGAL_NAME,
) -> BankAccount:
    """A saved destination, written directly.

    The save path is exercised in `test_bank_accounts.py`; these tests are about
    what happens to money once a destination exists, so they should not have to go
    through it to get one.
    """
    return BankAccount.objects.create(
        user=user,
        bank_code=bank_code,
        account_number=account_number,
        account_holder_name=holder,
        name_checked_by=NameCheckedBy.IDENTITY,
    )


def body(user: User, **overrides: Any) -> dict[str, Any]:
    """A withdrawal request: an amount and a saved account, nothing else.

    Reuses the user's existing account when there is one, because the unique
    constraint refuses a second identical row — which is the point of that
    constraint, and a nuisance in a helper.
    """
    account = BankAccount.objects.filter(user=user).first() or make_bank_account(user)
    data: dict[str, Any] = {"amount": 100000, "bank_account_id": str(account.id)}
    data.update(overrides)
    return data


def request_withdrawal(user: User, **overrides: Any) -> Withdrawal:
    with patch.object(xendit, "create_payout", return_value=PAYOUT):
        return withdrawal_service.request_withdrawal(user, body(user, **overrides))


@override_settings(XENDIT_MODE="live")
class ReserveTests(ThrottleIsolatedTestCase):
    """Live mode, because that is the only mode that calls the gateway."""

    def setUp(self) -> None:
        self.user = make_user()
        fund(self.user, "1000000")

    def test_the_funds_leave_available_and_land_in_clearing(self) -> None:
        withdrawal = request_withdrawal(self.user)

        self.assertEqual(withdrawal.status, WithdrawalStatus.PROCESSING)
        self.assertEqual(
            balance_for(account_for(self.user)).available,
            Decimal("1000000") - withdrawal.total_debited,
        )
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_the_fee_is_charged_with_the_amount(self) -> None:
        withdrawal = request_withdrawal(self.user, amount=100000)

        self.assertEqual(withdrawal.fee, Decimal("2500.00"))
        self.assertEqual(withdrawal.total_debited, Decimal("102500.00"))
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("897500.00")
        )

    def test_the_destination_is_copied_onto_the_row(self) -> None:
        """A later edit to a saved account must not rewrite where money went."""
        withdrawal = request_withdrawal(self.user)

        self.assertEqual(withdrawal.bank_code, "BCA")
        self.assertEqual(withdrawal.account_number, "1234567890")
        self.assertEqual(withdrawal.account_holder_name, LEGAL_NAME)

    def test_the_gateway_is_asked_with_the_reserved_amount(self) -> None:
        """The user pays the fee; the recipient receives the amount."""
        captured: dict[str, Any] = {}

        def fake(**kwargs: Any) -> dict[str, Any]:
            captured.update(kwargs)
            return PAYOUT

        with patch.object(xendit, "create_payout", side_effect=fake):
            withdrawal_service.request_withdrawal(
                self.user, body(self.user, amount=100000)
            )

        self.assertEqual(captured["amount"], Decimal("100000.00"))
        self.assertEqual(captured["bank_code"], "BCA")
        self.assertEqual(captured["account_holder_name"], LEGAL_NAME)


class EligibilityTests(ThrottleIsolatedTestCase):
    def setUp(self) -> None:
        self.user = make_user()
        fund(self.user, "1000000")

    def test_an_unverified_account_cannot_withdraw(self) -> None:
        """The whole reason verification exists."""
        self.user.verification_status = VerificationStatus.UNVERIFIED
        self.user.save()

        with self.assertRaises(ServiceError) as caught:
            request_withdrawal(self.user)

        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(
            caught.exception.code, ErrorCode.IDENTITY_VERIFICATION_REQUIRED
        )
        self.assertEqual(Withdrawal.objects.count(), 0)

    def test_a_verified_account_with_no_identity_on_file_is_refused(self) -> None:
        """Seeded accounts are verified without a submission. Refuse, do not skip."""
        seeded = make_user(verified=True, legal_name=None)
        fund(seeded, "1000000")

        with self.assertRaises(ServiceError) as caught:
            request_withdrawal(seeded)

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.IDENTITY_NOT_ON_FILE)

    def test_a_saved_name_that_no_longer_matches_the_identity_is_refused(self) -> None:
        """The name is checked twice, and this is the second time.

        An account is saved only after its holder name matched the verified legal
        name. Re-verification can replace that name afterwards, and a saved row
        must not keep routing money to the one that was superseded.
        """
        account = make_bank_account(self.user, holder="Budi Santosa")
        VerificationSubmission.objects.filter(user=self.user).update(
            legal_name="Budi Santoso Wijaya"
        )

        with self.assertRaises(ServiceError) as caught:
            request_withdrawal(self.user, bank_account_id=str(account.id))

        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(caught.exception.code, ErrorCode.BANK_ACCOUNT_HOLDER_MISMATCH)
        self.assertEqual(Withdrawal.objects.count(), 0)

    def test_case_and_spacing_differences_are_accepted(self) -> None:
        """A bank compares the string; a person would call these a match."""
        account = make_bank_account(self.user, holder="  BUDI   santoso ")

        withdrawal = request_withdrawal(self.user, bank_account_id=str(account.id))

        self.assertEqual(withdrawal.status, WithdrawalStatus.PROCESSING)

    def test_an_account_belonging_to_someone_else_is_not_found(self) -> None:
        """404, not 403: whether an id exists is not a stranger's business."""
        other = make_user()
        account = make_bank_account(other)

        with self.assertRaises(ServiceError) as caught:
            request_withdrawal(self.user, bank_account_id=str(account.id))

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.BANK_ACCOUNT_NOT_FOUND)
        self.assertEqual(Withdrawal.objects.count(), 0)

    def test_a_withdrawal_without_a_saved_account_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            request_withdrawal(self.user, bank_account_id=None)

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.BANK_ACCOUNT_REQUIRED)
        self.assertEqual(Withdrawal.objects.count(), 0)


class ValidationTests(ThrottleIsolatedTestCase):
    def setUp(self) -> None:
        self.user = make_user()
        fund(self.user, "1000000")

    def test_a_balance_that_does_not_cover_amount_plus_fee_is_refused(self) -> None:
        poor = make_user()
        fund(poor, "100000")

        with self.assertRaises(ServiceError) as caught:
            request_withdrawal(poor, amount=100000)

        self.assertEqual(caught.exception.status_code, 402)
        self.assertEqual(caught.exception.code, ErrorCode.INSUFFICIENT_BALANCE)
        self.assertEqual(Withdrawal.objects.filter(user=poor).count(), 0)

    def test_below_the_minimum_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            request_withdrawal(self.user, amount=9999)

        self.assertEqual(caught.exception.code, ErrorCode.WITHDRAWAL_BELOW_MINIMUM)

    def test_a_fractional_amount_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            request_withdrawal(self.user, amount="100000.5")

        self.assertEqual(caught.exception.code, ErrorCode.AMOUNT_NOT_WHOLE)


@override_settings(XENDIT_MODE="live")
class GatewayFailureTests(ThrottleIsolatedTestCase):
    """Live mode: the only mode in which a refused payout reaches the reversal."""

    def setUp(self) -> None:
        self.user = make_user()
        fund(self.user, "1000000")

    def test_a_refused_payout_gives_the_money_back(self) -> None:
        """Nothing was sent, so nothing should be gone."""
        with (
            patch.object(
                xendit,
                "create_payout",
                side_effect=ServiceError(
                    "The payment gateway refused the request",
                    502,
                    code=ErrorCode.PAYMENT_GATEWAY_REJECTED,
                ),
            ),
            self.assertRaises(ServiceError),
        ):
            withdrawal_service.request_withdrawal(self.user, body(self.user))

        withdrawal = Withdrawal.objects.get(user=self.user)
        self.assertEqual(withdrawal.status, WithdrawalStatus.FAILED)
        self.assertEqual(withdrawal.failure_code, "GATEWAY_UNAVAILABLE")
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("1000000.00")
        )
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_the_fee_comes_back_too(self) -> None:
        """A withdrawal that did not happen must cost nothing."""
        with (
            patch.object(
                xendit,
                "create_payout",
                side_effect=ServiceError(
                    "down", 503, code=ErrorCode.PAYMENT_GATEWAY_UNREACHABLE
                ),
            ),
            self.assertRaises(ServiceError),
        ):
            withdrawal_service.request_withdrawal(self.user, body(self.user))

        withdrawal = Withdrawal.objects.get(user=self.user)
        self.assertGreater(withdrawal.fee, Decimal("0"))
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("1000000.00")
        )

    def test_the_reversal_is_recorded_in_the_ledger(self) -> None:
        with (
            patch.object(
                xendit,
                "create_payout",
                side_effect=ServiceError(
                    "down", 503, code=ErrorCode.PAYMENT_GATEWAY_UNREACHABLE
                ),
            ),
            self.assertRaises(ServiceError),
        ):
            withdrawal_service.request_withdrawal(self.user, body(self.user))

        events = set(LedgerTransaction.objects.values_list("event_type", flat=True))
        self.assertIn(EventType.WITHDRAWAL_RESERVE, events)
        self.assertIn(EventType.WITHDRAWAL_REVERSAL, events)


class SettlementTests(ThrottleIsolatedTestCase):
    def setUp(self) -> None:
        self.user = make_user()
        fund(self.user, "1000000")
        self.withdrawal = request_withdrawal(self.user)

    def test_a_succeeded_payout_removes_the_money_from_the_system(self) -> None:
        withdrawal_service.settle(self.withdrawal.id)

        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.SUCCEEDED)
        self.assertIsNotNone(self.withdrawal.settled_at)
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("897500.00")
        )
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_the_clearing_account_ends_empty(self) -> None:
        withdrawal_service.settle(self.withdrawal.id)

        from apps.wallet.services.withdrawals import _clearing_account

        clearing = balance_for(_clearing_account(self.withdrawal.id))
        self.assertEqual(clearing.available, Decimal("0.00"))

    def test_settling_twice_posts_once(self) -> None:
        withdrawal_service.settle(self.withdrawal.id)
        withdrawal_service.settle(self.withdrawal.id)

        settles = LedgerTransaction.objects.filter(
            event_type=EventType.WITHDRAWAL_SETTLE
        ).count()
        self.assertEqual(settles, 1)

    def test_a_failed_payout_returns_the_full_amount_and_fee(self) -> None:
        withdrawal_service.fail(self.withdrawal.id, code="INVALID_DESTINATION")

        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.FAILED)
        self.assertEqual(self.withdrawal.failure_code, "INVALID_DESTINATION")
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("1000000.00")
        )
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_a_reversal_after_settlement_still_returns_the_money(self) -> None:
        """A bounceback: the bank credited, then pulled it back."""
        withdrawal_service.settle(self.withdrawal.id)

        withdrawal_service.fail(
            self.withdrawal.id, code="BOUNCED", reversed_after_settlement=True
        )

        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.REVERSED)
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("1000000.00")
        )
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_a_failure_after_success_is_ignored(self) -> None:
        """A stale retry must not credit money that reached the bank."""
        withdrawal_service.settle(self.withdrawal.id)

        with self.assertLogs("apps.wallet.services.withdrawals", level="WARNING"):
            withdrawal_service.fail(self.withdrawal.id, code="STALE")

        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.SUCCEEDED)
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("897500.00")
        )

    def test_a_success_after_failure_is_ignored(self) -> None:
        withdrawal_service.fail(self.withdrawal.id, code="FAILED")

        with self.assertLogs("apps.wallet.services.withdrawals", level="WARNING"):
            withdrawal_service.settle(self.withdrawal.id)

        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.FAILED)
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("1000000.00")
        )


class CallbackRoutingTests(ThrottleIsolatedTestCase):
    def setUp(self) -> None:
        self.user = make_user()
        fund(self.user, "1000000")
        self.withdrawal = request_withdrawal(self.user)

    def payload(self, status: str, **overrides: Any) -> dict[str, Any]:
        # Built from the row, because in test mode no gateway call happens and
        # `provider_ref` stays the placeholder we generated.
        data: dict[str, Any] = {
            "payout_id": self.withdrawal.provider_ref,
            "reference_id": self.withdrawal.external_id,
            "status": status,
        }
        data.update(overrides)
        return {"event": f"v3_payout.{status.lower()}", "data": data}

    def test_succeeded_settles(self) -> None:
        result = withdrawal_service.apply_callback(self.payload("SUCCEEDED"))

        self.assertEqual(result.status, WithdrawalStatus.SUCCEEDED)

    def test_failed_returns_the_money(self) -> None:
        result = withdrawal_service.apply_callback(self.payload("FAILED"))

        self.assertEqual(result.status, WithdrawalStatus.FAILED)
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("1000000.00")
        )

    def test_rejected_returns_the_money(self) -> None:
        result = withdrawal_service.apply_callback(self.payload("REJECTED"))

        self.assertEqual(result.status, WithdrawalStatus.FAILED)

    def test_reversed_returns_the_money_from_the_external_account(self) -> None:
        withdrawal_service.apply_callback(self.payload("SUCCEEDED"))

        result = withdrawal_service.apply_callback(self.payload("REVERSED"))

        self.assertEqual(result.status, WithdrawalStatus.REVERSED)
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("1000000.00")
        )

    def test_accepted_leaves_it_processing(self) -> None:
        result = withdrawal_service.apply_callback(self.payload("ACCEPTED"))

        self.assertEqual(result.status, WithdrawalStatus.PROCESSING)

    def test_pending_compliance_leaves_it_processing(self) -> None:
        result = withdrawal_service.apply_callback(self.payload("PENDING_COMPLIANCE"))

        self.assertEqual(result.status, WithdrawalStatus.PROCESSING)

    def test_an_unknown_payout_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            withdrawal_service.apply_callback(
                self.payload("SUCCEEDED", payout_id="po-nope", reference_id="nope")
            )

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.WITHDRAWAL_NOT_FOUND)

    def test_a_payload_without_data_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            withdrawal_service.apply_callback({"event": "v3_payout.succeeded"})

        self.assertEqual(caught.exception.code, ErrorCode.WEBHOOK_PAYLOAD_INVALID)


class EndpointTests(ThrottleIsolatedTestCase):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user()
        fund(self.user, "1000000")
        self.api.force_authenticate(self.user)

    def post(self, path: str, data: dict[str, Any] | None = None) -> HttpResponse:
        return cast(HttpResponse, self.api.post(path, data or {}, format="json"))

    def test_requesting_requires_authentication(self) -> None:
        self.api.force_authenticate(None)

        self.assertEqual(
            self.post("/api/v1/wallet/withdrawals/", body(self.user)).status_code, 401
        )

    def test_a_request_returns_the_withdrawal(self) -> None:
        with patch.object(xendit, "create_payout", return_value=PAYOUT):
            response = self.post("/api/v1/wallet/withdrawals/", body(self.user))

        self.assertEqual(response.status_code, 201)
        data = json.loads(response.content)["data"]
        self.assertEqual(data["status"], "processing")
        self.assertEqual(data["amount"], "100000.00")
        self.assertEqual(data["fee"], "2500.00")
        self.assertEqual(data["total_debited"], "102500.00")
        # Provenance: the response names the saved account the details came from.
        self.assertEqual(
            data["bank_account_id"],
            str(BankAccount.objects.get(user=self.user).id),
        )

    def test_the_account_number_is_masked(self) -> None:
        with patch.object(xendit, "create_payout", return_value=PAYOUT):
            response = self.post("/api/v1/wallet/withdrawals/", body(self.user))

        data = json.loads(response.content)["data"]
        self.assertEqual(data["account_number"], "******7890")
        self.assertNotIn("1234567890", response.content.decode())

    def test_an_insufficient_balance_answers_402(self) -> None:
        poor = make_user()
        fund(poor, "50000")
        self.api.force_authenticate(poor)

        response = self.post("/api/v1/wallet/withdrawals/", body(poor, amount=100000))

        self.assertEqual(response.status_code, 402)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.INSUFFICIENT_BALANCE,
        )

    def test_an_account_that_is_not_the_callers_answers_404(self) -> None:
        other = make_user()
        account = make_bank_account(other)

        response = self.post(
            "/api/v1/wallet/withdrawals/",
            {"amount": 100000, "bank_account_id": str(account.id)},
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.BANK_ACCOUNT_NOT_FOUND,
        )

    def test_an_inline_destination_is_not_accepted(self) -> None:
        """The old body shape must fail loudly, not silently pick something."""
        response = self.post(
            "/api/v1/wallet/withdrawals/",
            {
                "amount": 100000,
                "bank_code": "BCA",
                "account_number": "1234567890",
                "account_holder_name": LEGAL_NAME,
            },
        )

        self.assertEqual(response.status_code, 400)
        body = json.loads(response.content)
        self.assertEqual(body["error"]["code"], ErrorCode.BANK_ACCOUNT_REQUIRED)
        self.assertIn("bank_account_id", body["error"]["details"])

    def test_an_unverified_account_answers_403(self) -> None:
        unverified = make_user(verified=False)
        fund(unverified, "1000000")
        # A row written before the account lost its standing — the withdrawal path
        # must refuse on its own, not rely on the save path having done so.
        account = make_bank_account(unverified)
        self.api.force_authenticate(unverified)

        response = self.post(
            "/api/v1/wallet/withdrawals/",
            {"amount": 100000, "bank_account_id": str(account.id)},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.IDENTITY_VERIFICATION_REQUIRED,
        )

    def test_a_withdrawal_can_be_read_back_by_its_owner(self) -> None:
        withdrawal = request_withdrawal(self.user)

        response = cast(
            HttpResponse, self.api.get(f"/api/v1/wallet/withdrawals/{withdrawal.id}/")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content)["data"]["id"], str(withdrawal.id))

    def test_someone_elses_withdrawal_is_not_found(self) -> None:
        other = make_user()
        fund(other, "1000000")
        withdrawal = request_withdrawal(other)

        response = cast(
            HttpResponse, self.api.get(f"/api/v1/wallet/withdrawals/{withdrawal.id}/")
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.WITHDRAWAL_NOT_FOUND,
        )


@override_settings(XENDIT_WEBHOOK_TOKEN="secret-token")
class WebhookEndpointTests(ThrottleIsolatedTestCase):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user()
        fund(self.user, "1000000")
        self.withdrawal = request_withdrawal(self.user)

    def post(
        self, payload: dict[str, Any], token: str | None = "secret-token"
    ) -> HttpResponse:
        headers: dict[str, Any] = {}
        if token is not None:
            headers["HTTP_X_CALLBACK_TOKEN"] = token
        return cast(
            HttpResponse,
            self.api.post(
                "/api/v1/wallet/withdrawals/webhook/", payload, format="json", **headers
            ),
        )

    def payload(self, status: str = "SUCCEEDED") -> dict[str, Any]:
        return {
            "event": "v3_payout.succeeded",
            "data": {
                "payout_id": self.withdrawal.provider_ref,
                "reference_id": self.withdrawal.external_id,
                "status": status,
            },
        }

    def test_the_webhook_needs_no_account(self) -> None:
        self.assertEqual(self.post(self.payload()).status_code, 200)

    def test_a_wrong_token_is_refused(self) -> None:
        response = self.post(self.payload(), token="wrong")

        self.assertEqual(response.status_code, 401)
        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.PROCESSING)

    def test_a_verified_callback_settles(self) -> None:
        response = self.post(self.payload())

        self.assertEqual(response.status_code, 200)
        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.SUCCEEDED)


class SimulateTests(ThrottleIsolatedTestCase):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user()
        fund(self.user, "1000000")
        self.withdrawal = request_withdrawal(self.user)
        self.api.force_authenticate(self.user)

    def simulate(self, **data: Any) -> HttpResponse:
        return cast(
            HttpResponse,
            self.api.post(
                f"/api/v1/wallet/withdrawals/{self.withdrawal.id}/simulate/",
                data,
                format="json",
            ),
        )

    def test_success_settles_and_removes_the_money(self) -> None:
        response = self.simulate()

        self.assertEqual(response.status_code, 200)
        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.SUCCEEDED)
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("897500.00")
        )

    def test_failure_returns_the_money(self) -> None:
        response = self.simulate(outcome="fail")

        self.assertEqual(response.status_code, 200)
        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.FAILED)
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("1000000.00")
        )

    def test_live_mode_does_not_expose_the_endpoint(self) -> None:
        with self.settings(XENDIT_MODE="live"):
            response = self.simulate()

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.RESOURCE_NOT_FOUND,
        )

    def test_a_settled_withdrawal_cannot_be_simulated_again(self) -> None:
        self.simulate()

        self.assertEqual(self.simulate().status_code, 409)


class InvariantTests(ThrottleIsolatedTestCase):
    def test_the_books_balance_through_a_full_withdrawal(self) -> None:
        user = make_user()
        fund(user, "1000000")

        request_withdrawal(user)
        withdrawal = Withdrawal.objects.get(user=user)
        withdrawal_service.settle(withdrawal.id)

        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_the_books_balance_through_a_failed_withdrawal(self) -> None:
        user = make_user()
        fund(user, "1000000")

        request_withdrawal(user)
        withdrawal = Withdrawal.objects.get(user=user)
        withdrawal_service.fail(withdrawal.id, code="NOPE")

        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_held_funds_are_untouched_by_a_withdrawal(self) -> None:
        """Escrow money is committed to a quest; it is not available to send."""
        user = make_user()
        fund(user, "1000000")

        request_withdrawal(user, amount=100000)

        self.assertEqual(held_balance(user), Decimal("0.00"))


@override_settings(XENDIT_SECRET_KEY="xnd_development_test_key")
class ReconcileTests(ThrottleIsolatedTestCase):
    """The sweep that catches a payout whose callback never arrived."""

    def setUp(self) -> None:
        self.user = make_user()
        fund(self.user, "1000000")
        self.withdrawal = request_withdrawal(self.user)

    def reconcile(self, payout: dict[str, Any], *args: str) -> str:
        out = StringIO()
        with patch.object(xendit, "fetch_payout", return_value=payout):
            call_command("reconcile_withdrawals", *args, stdout=out)
        return out.getvalue()

    def test_a_succeeded_payout_is_settled(self) -> None:
        self.reconcile({"status": "SUCCEEDED"})

        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.SUCCEEDED)
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("897500.00")
        )

    def test_a_failed_payout_is_reversed(self) -> None:
        self.reconcile({"status": "FAILED", "failure_code": "INVALID_DESTINATION"})

        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.FAILED)
        self.assertEqual(self.withdrawal.failure_code, "INVALID_DESTINATION")
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("1000000.00")
        )

    def test_a_reversed_payout_returns_the_money(self) -> None:
        withdrawal_service.settle(self.withdrawal.id)

        self.reconcile({"status": "REVERSED"}, "--id", str(self.withdrawal.id))

        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.REVERSED)

    def test_an_accepted_payout_is_left_alone(self) -> None:
        self.reconcile({"status": "ACCEPTED"})

        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.PROCESSING)

    def test_running_twice_posts_once(self) -> None:
        self.reconcile({"status": "SUCCEEDED"})
        self.reconcile({"status": "SUCCEEDED"}, "--id", str(self.withdrawal.id))

        settles = LedgerTransaction.objects.filter(
            event_type=EventType.WITHDRAWAL_SETTLE
        ).count()
        self.assertEqual(settles, 1)

    def test_a_dry_run_changes_nothing(self) -> None:
        self.reconcile({"status": "SUCCEEDED"}, "--dry-run")

        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.PROCESSING)

    def test_reconciling_without_a_key_is_refused(self) -> None:
        from django.core.management.base import CommandError

        with self.settings(XENDIT_SECRET_KEY=""), self.assertRaises(CommandError):
            call_command("reconcile_withdrawals", stdout=StringIO())
