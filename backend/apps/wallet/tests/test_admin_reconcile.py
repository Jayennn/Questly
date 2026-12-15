"""E-66: an Admin resolves a payout the gateway never answered.

The endpoint is a money movement, so the tests that matter are the ones a
plausible-looking implementation would fail: a refund that credits the wrong
amount, a second reconciliation of a resolved row, a late callback that reverses
money a person already settled, and a resolution with no evidence behind it.

The two outcomes are not symmetric and are tested separately:

- **succeeded** moves reserved funds out of the system (`clearing -> external`).
  The user's balance must not move — the reserve already debited them.
- **failed** returns the whole debit, fee included, to the user's available
  balance. A withdrawal that did not happen costs nothing.
"""

import json
from decimal import Decimal
from itertools import count
from typing import Any, cast

from django.contrib.auth.hashers import make_password
from django.http import HttpResponse
from django.test import override_settings
from rest_framework.test import APIClient

from apps.audit.models import AuditAction, AuditLog
from apps.users.enums import Role, VerificationDecision, VerificationStatus
from apps.users.models import User, VerificationSubmission
from apps.wallet.enums import WithdrawalStatus
from apps.wallet.models import BankAccount, Withdrawal
from apps.wallet.services import account_for, balance_for, credit, global_sum
from apps.wallet.services import withdrawals as withdrawal_service
from apps.wallet.services.xendit import PAYOUT_SUCCEEDED
from config.errors import ErrorCode
from config.testing import ThrottleIsolatedTestCase

PASSWORD = "Password123!"
_SEQUENCE = count(1)
LEGAL_NAME = "Budi Santoso"

PAYOUT = {
    "payout_id": "po-reconcile-1",
    "id": "po-reconcile-1",
    "status": "ACCEPTED",
    "reference_id": "withdrawal_reconcile",
}

REASON = "Gateway dashboard shows the payout settled on 1 December."


def make_user(*, role: str = Role.USER) -> User:
    index = next(_SEQUENCE)
    user = User.objects.create(
        username=f"reconcile{index}",
        email=f"reconcile{index}@questly.app",
        phone_number=f"+62812346{index:05d}",
        password=make_password(PASSWORD),
        is_email_verified=True,
        role=role,
        verification_status=VerificationStatus.VERIFIED,
    )
    VerificationSubmission.objects.create(
        user=user,
        legal_name=LEGAL_NAME,
        id_number="3201234567890123",
        status=VerificationDecision.APPROVED,
    )
    return user


def fund(user: User, amount: str = "1000000") -> None:
    credit(user, Decimal(amount), idempotency_key=f"top_up:test:{user.id}")


def in_flight(user: User) -> Withdrawal:
    """A reserved, unresolved withdrawal — the row an operator reconciles.

    Created through the real request path (test mode stops after the reserve, so
    no gateway is called), then given a learned payout id, which is the state a
    row is in when a callback would refer to it by `payout_id`.
    """
    account = BankAccount.objects.create(
        user=user,
        bank_code="BCA",
        account_number="1234567890",
        account_holder_name=LEGAL_NAME,
    )
    withdrawal, _created = withdrawal_service.request_withdrawal(
        user, {"amount": 100000, "bank_account_id": str(account.id)}
    )
    withdrawal.provider_ref = "po-reconcile-1"
    withdrawal.save(update_fields=["provider_ref", "updated_at"])
    return withdrawal


@override_settings(XENDIT_MODE="test")
class ReconcileEndpointTests(ThrottleIsolatedTestCase):
    api: APIClient

    def setUp(self) -> None:
        self.api = APIClient()
        self.admin = make_user(role=Role.ADMIN)
        self.user = make_user()
        fund(self.user)
        # Reserved: the money sits in clearing, not in the user's balance.
        self.withdrawal = in_flight(self.user)

    # ------------------------------------------------------------------ helpers

    def authenticate(self, user: User) -> None:
        self.api.force_authenticate(user)

    def post(self, path: str, data: dict[str, Any]) -> HttpResponse:
        return cast(HttpResponse, self.api.post(path, data, format="json"))

    def body(self, response: HttpResponse) -> dict[str, Any]:
        return cast(dict[str, Any], json.loads(response.content))

    def reconcile(self, **overrides: Any) -> HttpResponse:
        data: dict[str, Any] = {
            "outcome": "succeeded",
            "provider_reference": "po-reconcile-1",
            "reason": REASON,
        }
        data.update(overrides)
        return self.post(
            f"/api/v1/admin/withdrawals/{self.withdrawal.id}/reconcile/", data
        )

    def available(self) -> Decimal:
        return balance_for(account_for(self.user)).available

    # ------------------------------------------------------------- authorization

    def test_an_ordinary_account_is_refused(self) -> None:
        self.authenticate(self.user)

        response = self.reconcile()

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.PERMISSION_DENIED
        )
        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.PROCESSING)

    def test_an_unauthenticated_caller_is_refused(self) -> None:
        response = self.reconcile()

        self.assertEqual(response.status_code, 401)

    # ------------------------------------------------------------ to succeeded

    def test_reconciling_as_succeeded_settles_without_touching_the_balance(
        self,
    ) -> None:
        self.authenticate(self.admin)
        before = self.available()

        response = self.reconcile(outcome="succeeded")

        self.assertEqual(response.status_code, 200)
        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.SUCCEEDED)
        self.assertIsNotNone(self.withdrawal.settled_at)
        # The reserve already debited the user; a settlement moves clearing to
        # external and must not credit them back.
        self.assertEqual(self.available(), before)
        # Nothing is left in the system: the clearing pot is empty and the
        # gateway account holds the outflow.
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_reconciling_records_the_evidence_and_the_operator(self) -> None:
        self.authenticate(self.admin)

        self.reconcile(outcome="succeeded", provider_reference="po-from-dashboard")

        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.reconciled_by, self.admin)
        self.assertIsNotNone(self.withdrawal.reconciled_at)
        self.assertEqual(self.withdrawal.reconciliation_reference, "po-from-dashboard")
        self.assertEqual(self.withdrawal.reconciliation_note, REASON)

    def test_reconciling_writes_an_audit_entry_naming_the_operator(self) -> None:
        self.authenticate(self.admin)

        self.reconcile(outcome="succeeded")

        entry = AuditLog.objects.filter(
            action=AuditAction.WITHDRAWAL_RECONCILED,
            object_id=self.withdrawal.id,
        ).first()
        self.assertIsNotNone(entry)
        assert entry is not None
        self.assertEqual(entry.actor, self.admin)
        self.assertEqual(entry.metadata["previous_status"], "processing")
        self.assertEqual(entry.metadata["new_status"], "succeeded")
        self.assertEqual(entry.metadata["reason"], REASON)
        self.assertEqual(entry.metadata["provider_reference"], "po-reconcile-1")
        # The destination is a bank detail and must not be copied into the log.
        self.assertNotIn("account_number", entry.metadata)

    # --------------------------------------------------------------- to failed

    def test_reconciling_as_failed_returns_the_whole_debit(self) -> None:
        self.authenticate(self.admin)
        before = self.available()

        response = self.reconcile(outcome="failed")

        self.assertEqual(response.status_code, 200)
        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.FAILED)
        # Amount *and* fee: a payout that did not happen costs nothing.
        self.assertEqual(self.available(), before + Decimal("102500.00"))
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_the_failed_response_states_the_refund(self) -> None:
        self.authenticate(self.admin)

        body = self.body(self.reconcile(outcome="failed"))

        self.assertEqual(body["data"]["refunded"]["amount"], "102500.00")
        self.assertEqual(body["data"]["withdrawal"]["status"], "failed")

    def test_reconciling_as_failed_writes_a_reversal_posting(self) -> None:
        self.authenticate(self.admin)

        self.reconcile(outcome="failed")

        # The ledger key is what makes the refund idempotent; a second posting of
        # the same event would be refused by it.
        from apps.wallet.models import LedgerTransaction

        self.assertTrue(
            LedgerTransaction.objects.filter(
                idempotency_key=f"withdrawal_reversal:{self.withdrawal.id}"
            ).exists()
        )

    def test_reconciling_as_failed_records_the_operator(self) -> None:
        self.authenticate(self.admin)

        self.reconcile(outcome="failed")

        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.reconciled_by, self.admin)
        self.assertEqual(self.withdrawal.failure_code, "RECONCILED_FAILED")
        entry = AuditLog.objects.get(
            action=AuditAction.WITHDRAWAL_RECONCILED, object_id=self.withdrawal.id
        )
        self.assertEqual(entry.metadata["new_status"], "failed")

    # ------------------------------------------------------------- concurrency

    def test_a_second_reconciliation_is_refused(self) -> None:
        self.authenticate(self.admin)
        self.assertEqual(self.reconcile(outcome="failed").status_code, 200)
        balance_after_first = self.available()

        response = self.reconcile(outcome="failed")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.body(response)["error"]["code"],
            ErrorCode.WITHDRAWAL_ALREADY_RESOLVED,
        )
        # The refused call moved no money.
        self.assertEqual(self.available(), balance_after_first)

    def test_a_settled_row_cannot_be_reconciled_as_failed(self) -> None:
        """The direction that would double-refund is the one to guard."""
        self.authenticate(self.admin)
        self.assertEqual(self.reconcile(outcome="succeeded").status_code, 200)
        before = self.available()

        response = self.reconcile(outcome="failed")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.available(), before)

    def test_a_late_success_callback_cannot_reverse_a_reconciled_refund(self) -> None:
        self.authenticate(self.admin)
        self.assertEqual(self.reconcile(outcome="failed").status_code, 200)
        balance_after_refund = self.available()

        # The gateway's own callback arrives afterwards saying the payout
        # succeeded. Honouring it would mark money gone that has been returned.
        result = withdrawal_service.apply_callback(
            {
                "status": PAYOUT_SUCCEEDED,
                "data": {"payout_id": "po-reconcile-1", "status": "SUCCEEDED"},
            }
        )

        self.assertEqual(result.status, WithdrawalStatus.FAILED)
        self.assertEqual(self.available(), balance_after_refund)
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_a_late_failure_callback_cannot_refund_a_reconciled_settlement(
        self,
    ) -> None:
        self.authenticate(self.admin)
        self.assertEqual(self.reconcile(outcome="succeeded").status_code, 200)
        before = self.available()

        result = withdrawal_service.apply_callback(
            {
                "status": "FAILED",
                "data": {"payout_id": "po-reconcile-1", "status": "FAILED"},
            }
        )

        self.assertEqual(result.status, WithdrawalStatus.SUCCEEDED)
        self.assertEqual(self.available(), before)

    # -------------------------------------------------------------- validation

    def test_a_missing_reason_is_refused(self) -> None:
        self.authenticate(self.admin)

        response = self.reconcile(reason="")

        self.assertEqual(response.status_code, 400)
        body = self.body(response)
        self.assertEqual(
            body["error"]["code"], ErrorCode.WITHDRAWAL_RECONCILIATION_INVALID
        )
        self.assertIn("reason", body["error"]["details"])
        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.PROCESSING)

    def test_a_missing_provider_reference_is_refused(self) -> None:
        self.authenticate(self.admin)

        response = self.reconcile(provider_reference="   ")

        self.assertEqual(response.status_code, 400)
        self.assertIn("provider_reference", self.body(response)["error"]["details"])

    def test_an_unknown_outcome_is_refused(self) -> None:
        self.authenticate(self.admin)

        response = self.reconcile(outcome="maybe")

        self.assertEqual(response.status_code, 400)
        self.assertIn("outcome", self.body(response)["error"]["details"])

    def test_an_unknown_withdrawal_is_a_404(self) -> None:
        self.authenticate(self.admin)

        response = self.post(
            "/api/v1/admin/withdrawals/00000000-0000-4000-8000-000000000000/reconcile/",
            {
                "outcome": "succeeded",
                "provider_reference": "po-1",
                "reason": REASON,
            },
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.WITHDRAWAL_NOT_FOUND
        )

    # ------------------------------------------------------------------ payload

    def test_the_queue_reports_who_reconciled_a_row(self) -> None:
        self.authenticate(self.admin)
        self.reconcile(outcome="succeeded")

        # `status=` (empty) lists every row: the queue defaults to `processing`,
        # and a reconciled row is no longer in flight.
        response = cast(
            HttpResponse, self.api.get("/api/v1/admin/withdrawals/?status=")
        )
        rows = self.body(response)["data"]["results"]
        row = next(r for r in rows if r["id"] == str(self.withdrawal.id))

        self.assertIsNotNone(row["reconciliation"])
        self.assertEqual(row["reconciliation"]["reconciled_by"], self.admin.username)
        self.assertEqual(row["reconciliation"]["provider_reference"], "po-reconcile-1")
        self.assertEqual(row["reconciliation"]["note"], REASON)

    def test_an_unreconciled_row_reports_no_reconciliation(self) -> None:
        self.authenticate(self.admin)

        response = cast(HttpResponse, self.api.get("/api/v1/admin/withdrawals/"))
        rows = self.body(response)["data"]["results"]
        row = next(r for r in rows if r["id"] == str(self.withdrawal.id))

        self.assertIsNone(row["reconciliation"])
