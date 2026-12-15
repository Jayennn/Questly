"""Withdrawals: the funds are committed before the gateway is asked.

The tests that matter are the ones a plausible-looking implementation would fail:
a payout requested before the money was reserved, an unverified account sending
money out, a destination whose name does not match the verified identity, a
failed payout that does not give the money back, a double callback that credits
twice, and a fee that is kept when the transfer never happened.
"""

import json
import threading
from decimal import Decimal
from io import StringIO
from itertools import count
from typing import Any, cast
from unittest.mock import patch

from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.db import IntegrityError, connection
from django.http import HttpResponse
from django.test import TransactionTestCase, override_settings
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
from apps.wallet.services.ledger import ZERO, Balance
from config.errors import ErrorCode, ServiceError
from config.testing import ThrottleIsolatedTestCase

PASSWORD = "Password123!"
_SEQUENCE = count(1)

# Captured before any patch, so the concurrency test can fall back to the real
# implementation after simulating a stale read.
real_balance = balance_for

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
        is_email_verified=True,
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
        withdrawal, _created = withdrawal_service.request_withdrawal(
            user, body(user, **overrides)
        )
        return withdrawal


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
    """Live mode: the only mode in which a refused payout reaches the reversal.

    The split that matters is whether the gateway may have acted. A 4xx is a
    refusal and the money comes back; a timeout, a 5xx or a duplicate-key 409
    leaves a payout that may exist, so the reserve stays and the row is resolved
    later.
    """

    def setUp(self) -> None:
        self.user = make_user()
        fund(self.user, "1000000")

    def _refuse(self, *, status: int, error_code: str = "") -> ServiceError:
        return ServiceError(
            "The payment gateway refused the request",
            502,
            code=ErrorCode.PAYMENT_GATEWAY_REJECTED,
            provider_status=status,
            provider_error_code=error_code,
        )

    def test_a_refused_payout_gives_the_money_back(self) -> None:
        """A 400 is the gateway saying it never accepted the request."""
        with (
            patch.object(xendit, "create_payout", side_effect=self._refuse(status=400)),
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
            patch.object(xendit, "create_payout", side_effect=self._refuse(status=422)),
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
            patch.object(xendit, "create_payout", side_effect=self._refuse(status=400)),
            self.assertRaises(ServiceError),
        ):
            withdrawal_service.request_withdrawal(self.user, body(self.user))

        events = set(LedgerTransaction.objects.values_list("event_type", flat=True))
        self.assertIn(EventType.WITHDRAWAL_RESERVE, events)
        self.assertIn(EventType.WITHDRAWAL_REVERSAL, events)

    def test_a_timeout_keeps_the_reserve_and_the_row_in_flight(self) -> None:
        """The payout may exist, so reversing would pay the bank and refund.

        A `URLError` has no HTTP status: the request may have been sent and
        processed before the connection died.
        """
        with patch.object(
            xendit,
            "create_payout",
            side_effect=ServiceError(
                "The payment gateway is unreachable",
                503,
                code=ErrorCode.PAYMENT_GATEWAY_UNREACHABLE,
            ),
        ):
            withdrawal, created = withdrawal_service.request_withdrawal(
                self.user, body(self.user)
            )

        self.assertTrue(created)
        self.assertEqual(withdrawal.status, WithdrawalStatus.PROCESSING)
        self.assertEqual(withdrawal.failure_code, "GATEWAY_UNCONFIRMED")
        # The reference id stands in for the payout id we never learned.
        self.assertEqual(withdrawal.provider_ref, withdrawal.external_id)
        self.assertLess(
            balance_for(account_for(self.user)).available, Decimal("1000000.00")
        )
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_a_server_error_keeps_the_reserve(self) -> None:
        """A 5xx may have done the work before failing."""
        with patch.object(
            xendit, "create_payout", side_effect=self._refuse(status=500)
        ):
            withdrawal, _created = withdrawal_service.request_withdrawal(
                self.user, body(self.user)
            )

        self.assertEqual(withdrawal.status, WithdrawalStatus.PROCESSING)
        self.assertLess(
            balance_for(account_for(self.user)).available, Decimal("1000000.00")
        )

    def test_a_duplicate_key_keeps_the_reserve(self) -> None:
        """409 DUPLICATE_ERROR means a payout already exists under our key."""
        with patch.object(
            xendit,
            "create_payout",
            side_effect=self._refuse(status=409, error_code="DUPLICATE_ERROR"),
        ):
            withdrawal, _created = withdrawal_service.request_withdrawal(
                self.user, body(self.user)
            )

        self.assertEqual(withdrawal.status, WithdrawalStatus.PROCESSING)
        self.assertEqual(withdrawal.failure_code, "GATEWAY_UNCONFIRMED")
        self.assertLess(
            balance_for(account_for(self.user)).available, Decimal("1000000.00")
        )

    def test_a_409_that_is_not_a_duplicate_is_a_refusal(self) -> None:
        """A 409 is not automatically "a payout exists".

        The payment-request contract uses 409 for `ACCOUNT_ALREADY_LINKED` too, so
        the status alone cannot decide. Only the duplicate error code does.
        """
        with (
            patch.object(
                xendit,
                "create_payout",
                side_effect=self._refuse(
                    status=409, error_code="ACCOUNT_ALREADY_LINKED"
                ),
            ),
            self.assertRaises(ServiceError),
        ):
            withdrawal_service.request_withdrawal(self.user, body(self.user))

        withdrawal = Withdrawal.objects.get(user=self.user)
        self.assertEqual(withdrawal.status, WithdrawalStatus.FAILED)
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("1000000.00")
        )


@override_settings(XENDIT_MODE="live")
class InFlightRetryTests(ThrottleIsolatedTestCase):
    """A retry must return the withdrawal that exists, not mint a second one."""

    def setUp(self) -> None:
        self.user = make_user()
        fund(self.user, "1000000")

    def _payouts(self) -> tuple[Any, list[dict[str, Any]]]:
        """A `create_payout` stand-in that mints a distinct payout id per call.

        `provider_ref` is unique, so a fixture that answers the same id twice
        would fail on the column rather than on the behaviour under test.
        """
        ids = count(1)
        calls: list[dict[str, Any]] = []

        def fake(**kwargs: Any) -> dict[str, Any]:
            calls.append(kwargs)
            payout_id = f"po-{next(ids)}"
            return {**PAYOUT, "payout_id": payout_id, "id": payout_id}

        return fake, calls

    def test_an_identical_retry_returns_the_same_withdrawal(self) -> None:
        fake, calls = self._payouts()

        with patch.object(xendit, "create_payout", side_effect=fake):
            first, first_created = withdrawal_service.request_withdrawal(
                self.user, body(self.user)
            )
            second, second_created = withdrawal_service.request_withdrawal(
                self.user, body(self.user)
            )

        self.assertTrue(first_created)
        self.assertFalse(second_created)
        self.assertEqual(first.id, second.id)
        self.assertEqual(Withdrawal.objects.filter(user=self.user).count(), 1)
        # The decisive assertion: one payout request, not two.
        self.assertEqual(len(calls), 1)
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_the_reserve_is_taken_once(self) -> None:
        with patch.object(xendit, "create_payout", side_effect=self._payouts()[0]):
            withdrawal_service.request_withdrawal(self.user, body(self.user))
            before = balance_for(account_for(self.user)).available
            withdrawal_service.request_withdrawal(self.user, body(self.user))

        self.assertEqual(balance_for(account_for(self.user)).available, before)
        self.assertEqual(
            LedgerTransaction.objects.filter(
                event_type=EventType.WITHDRAWAL_RESERVE
            ).count(),
            1,
        )

    def test_a_different_amount_proceeds_independently(self) -> None:
        with patch.object(xendit, "create_payout", side_effect=self._payouts()[0]):
            first, first_created = withdrawal_service.request_withdrawal(
                self.user, body(self.user, amount=100000)
            )
            second, second_created = withdrawal_service.request_withdrawal(
                self.user, body(self.user, amount=150000)
            )

        self.assertTrue(first_created)
        self.assertTrue(second_created)
        self.assertNotEqual(first.id, second.id)
        self.assertEqual(Withdrawal.objects.filter(user=self.user).count(), 2)

    def test_a_different_destination_proceeds_independently(self) -> None:
        # Both destinations are named explicitly: the helper's "reuse the
        # caller's account" picks whichever the database returns first, which
        # would make both requests target the same account and test nothing.
        primary = make_bank_account(self.user)
        other = make_bank_account(
            self.user, bank_code="BNI", account_number="9876543210"
        )

        with patch.object(xendit, "create_payout", side_effect=self._payouts()[0]):
            first, first_created = withdrawal_service.request_withdrawal(
                self.user, body(self.user, bank_account_id=str(primary.id))
            )
            second, second_created = withdrawal_service.request_withdrawal(
                self.user, body(self.user, bank_account_id=str(other.id))
            )

        self.assertTrue(first_created)
        self.assertTrue(second_created)
        self.assertNotEqual(first.id, second.id)
        self.assertNotEqual(first.account_number, second.account_number)

    def test_a_settled_withdrawal_does_not_block_a_new_one(self) -> None:
        """The constraint is on PROCESSING rows only."""
        with patch.object(xendit, "create_payout", side_effect=self._payouts()[0]):
            first, _ = withdrawal_service.request_withdrawal(self.user, body(self.user))
            withdrawal_service.settle(first.id)
            second, second_created = withdrawal_service.request_withdrawal(
                self.user, body(self.user)
            )

        self.assertTrue(second_created)
        self.assertNotEqual(first.id, second.id)

    def test_the_balance_is_rechecked_under_a_lock(self) -> None:
        """A stale pre-check must not be enough to overdraw the wallet.

        The pre-check reads the balance outside any transaction, so two
        concurrent requests can both see enough. This simulates exactly that: the
        first read lies high, the way it would if a second request had already
        committed between the read and the reserve. Only the re-check performed
        while holding the account lock sees the truth.
        """
        # A user whose real balance cannot cover the withdrawal; only the
        # simulated stale read says it can. A fresh user, because `setUp` funds
        # this class's user with a million.
        poor = make_user()
        fund(poor, "60000")
        stale = Balance(
            available=Decimal("1000000.00"),
            held=ZERO,
            entry_count=1,
            from_seq=1,
            to_seq=1,
        )
        calls: list[int] = []

        def lying_balance(account: Any) -> Any:
            calls.append(1)
            if len(calls) == 1:
                return stale
            return real_balance(account)

        with (
            patch.object(withdrawal_service, "balance_for", side_effect=lying_balance),
            patch.object(xendit, "create_payout", side_effect=self._payouts()[0]),
            self.assertRaises(ServiceError) as caught,
        ):
            withdrawal_service.request_withdrawal(poor, body(poor))

        self.assertEqual(caught.exception.code, ErrorCode.INSUFFICIENT_BALANCE)
        self.assertEqual(Withdrawal.objects.filter(user=poor).count(), 0)
        self.assertEqual(balance_for(account_for(poor)).available, Decimal("60000.00"))
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_the_database_refuses_a_second_identical_in_flight_row(self) -> None:
        """The guard is an invariant, not a convention the service happens to keep.

        Written directly, bypassing the service, so this fails if the conditional
        unique constraint is ever dropped.
        """
        with patch.object(xendit, "create_payout", side_effect=self._payouts()[0]):
            withdrawal_service.request_withdrawal(self.user, body(self.user))

        existing = Withdrawal.objects.get(user=self.user)
        with self.assertRaises(IntegrityError):
            Withdrawal.objects.create(
                user=self.user,
                amount=existing.amount,
                fee=existing.fee,
                total_debited=existing.total_debited,
                bank_code=existing.bank_code,
                account_number=existing.account_number,
                account_holder_name=existing.account_holder_name,
                status=WithdrawalStatus.PROCESSING,
                provider="xendit",
                provider_ref="withdrawal_dupe",
                external_id="withdrawal_dupe",
            )

    def test_losing_the_insert_race_returns_the_winners_row(self) -> None:
        """The `IntegrityError` recovery in `request_withdrawal` actually runs.

        The pre-check and the insert are not atomic together, so two concurrent
        retries can both pass the check and both attempt the insert. The loser
        gets an `IntegrityError` from the conditional constraint and must return
        the winner's row rather than raising.

        Simulated deterministically: `_identical_in_flight` reports "no row" on
        the pre-check only, which is exactly what the loser saw, and answers
        truthfully on the recovery read. If the recovery were moved inside the
        `atomic()` block this would fail, because the failed statement marks the
        transaction broken and the read would raise instead of returning a row.
        """
        real_lookup = withdrawal_service._identical_in_flight

        with patch.object(xendit, "create_payout", side_effect=self._payouts()[0]):
            winner, winner_created = withdrawal_service.request_withdrawal(
                self.user, body(self.user)
            )
        self.assertTrue(winner_created)

        answers = iter([None])  # the pre-check sees nothing; the recovery is real

        def racing_lookup(*args: Any, **kwargs: Any) -> Any:
            try:
                return next(answers)
            except StopIteration:
                return real_lookup(*args, **kwargs)

        with (
            patch.object(
                withdrawal_service, "_identical_in_flight", side_effect=racing_lookup
            ),
            patch.object(xendit, "create_payout", side_effect=self._payouts()[0]),
        ):
            recovered, recovered_created = withdrawal_service.request_withdrawal(
                self.user, body(self.user)
            )

        self.assertFalse(recovered_created)
        self.assertEqual(recovered.id, winner.id)
        # One row, so the constraint held and the loser created nothing.
        self.assertEqual(Withdrawal.objects.filter(user=self.user).count(), 1)
        self.assertEqual(
            LedgerTransaction.objects.filter(
                event_type=EventType.WITHDRAWAL_RESERVE
            ).count(),
            1,
        )
        self.assertEqual(global_sum(), Decimal("0.00"))


@override_settings(XENDIT_MODE="live")
@override_settings(XENDIT_SECRET_KEY="xnd_development_test_key")
class AmbiguousResolutionTests(ThrottleIsolatedTestCase):
    """An unconfirmed payout is resolved by replaying the same request.

    The key is pinned rather than read from `.env`: `is_configured()` gates the
    command, and CI provides no `XENDIT_SECRET_KEY`, so without this every test
    here would fail on a missing configuration rather than on its subject.
    """

    def setUp(self) -> None:
        self.user = make_user()
        fund(self.user, "1000000")

    def _unconfirmed(self) -> Withdrawal:
        with patch.object(
            xendit,
            "create_payout",
            side_effect=ServiceError(
                "The payment gateway is unreachable",
                503,
                code=ErrorCode.PAYMENT_GATEWAY_UNREACHABLE,
            ),
        ):
            withdrawal, _ = withdrawal_service.request_withdrawal(
                self.user, body(self.user)
            )
        return withdrawal

    def test_the_sweep_replays_with_the_original_reference_id(self) -> None:
        withdrawal = self._unconfirmed()
        captured: list[dict[str, Any]] = []

        def fake(**kwargs: Any) -> dict[str, Any]:
            captured.append(kwargs)
            return {"payout_id": "po-replayed", "status": "ACCEPTED"}

        with patch.object(xendit, "create_payout", side_effect=fake):
            call_command("reconcile_withdrawals", stdout=StringIO())

        self.assertEqual(len(captured), 1)
        # The same key as the original attempt, so the gateway returns the
        # original payout instead of sending a second one.
        self.assertEqual(captured[0]["reference_id"], withdrawal.external_id)
        self.assertEqual(captured[0]["amount"], withdrawal.amount)
        self.assertEqual(captured[0]["bank_code"], withdrawal.bank_code)
        self.assertEqual(captured[0]["account_number"], withdrawal.account_number)
        self.assertEqual(
            captured[0]["account_holder_name"], withdrawal.account_holder_name
        )

    def test_a_successful_replay_records_the_payout_id(self) -> None:
        withdrawal = self._unconfirmed()

        with patch.object(
            xendit,
            "create_payout",
            return_value={"payout_id": "po-replayed", "status": "ACCEPTED"},
        ):
            call_command("reconcile_withdrawals", stdout=StringIO())

        withdrawal.refresh_from_db()
        self.assertEqual(withdrawal.provider_ref, "po-replayed")
        self.assertEqual(withdrawal.status, WithdrawalStatus.PROCESSING)

    def test_a_replay_that_settled_settles_the_row(self) -> None:
        withdrawal = self._unconfirmed()

        with patch.object(
            xendit,
            "create_payout",
            return_value={"payout_id": "po-replayed", "status": "SUCCEEDED"},
        ):
            call_command("reconcile_withdrawals", stdout=StringIO())

        withdrawal.refresh_from_db()
        self.assertEqual(withdrawal.status, WithdrawalStatus.SUCCEEDED)
        self.assertEqual(withdrawal.provider_ref, "po-replayed")
        # The ambiguity marker described a row in flight, not a settled one.
        self.assertEqual(withdrawal.failure_code, "")
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_a_dry_run_never_replays_an_unconfirmed_payout(self) -> None:
        """A replay is a POST, so in a dry run it must not be issued at all.

        On a row with no payout id the replay *is* the request that creates the
        payout. A dry run that issued it would send money while claiming to
        change nothing.
        """
        withdrawal = self._unconfirmed()
        replayed: list[Any] = []

        with patch.object(
            xendit, "create_payout", side_effect=lambda **k: replayed.append(k)
        ):
            out = StringIO()
            call_command("reconcile_withdrawals", "--dry-run", stdout=out)

        self.assertEqual(replayed, [])
        self.assertIn("would replay", out.getvalue())
        withdrawal.refresh_from_db()
        self.assertEqual(withdrawal.status, WithdrawalStatus.PROCESSING)
        self.assertEqual(withdrawal.provider_ref, withdrawal.external_id)

    def test_a_simulated_success_is_never_replayed(self) -> None:
        """A test-mode row keeps the sentinel after settling; `--id` must not replay.

        `simulate_payout` settles without calling the gateway, so `provider_ref`
        stays equal to `external_id`. The `--id` branch is deliberately unfiltered
        by status, so without a status gate this would issue a real payout for a
        withdrawal that was only ever simulated.
        """
        withdrawal = self._unconfirmed()
        withdrawal_service.settle(withdrawal.id)
        replayed: list[Any] = []

        with patch.object(
            xendit, "create_payout", side_effect=lambda **k: replayed.append(k)
        ):
            call_command(
                "reconcile_withdrawals", "--id", str(withdrawal.id), stdout=StringIO()
            )

        self.assertEqual(replayed, [])
        withdrawal.refresh_from_db()
        self.assertEqual(withdrawal.status, WithdrawalStatus.SUCCEEDED)

    def test_a_simulated_failure_is_never_replayed(self) -> None:
        withdrawal = self._unconfirmed()
        withdrawal_service.fail(withdrawal.id, code="SIMULATED_FAILURE")
        replayed: list[Any] = []

        with patch.object(
            xendit, "create_payout", side_effect=lambda **k: replayed.append(k)
        ):
            call_command(
                "reconcile_withdrawals", "--id", str(withdrawal.id), stdout=StringIO()
            )

        self.assertEqual(replayed, [])
        withdrawal.refresh_from_db()
        self.assertEqual(withdrawal.status, WithdrawalStatus.FAILED)
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_a_known_payout_id_is_fetched_not_replayed(self) -> None:
        """Once the id is known, the sweep must not re-issue the request."""
        withdrawal = self._unconfirmed()
        Withdrawal.objects.filter(pk=withdrawal.pk).update(provider_ref="po-known")
        replayed: list[Any] = []

        with (
            patch.object(
                xendit,
                "fetch_payout",
                return_value={"payout_id": "po-known", "status": "ACCEPTED"},
            ),
            patch.object(
                xendit, "create_payout", side_effect=lambda **k: replayed.append(k)
            ),
        ):
            call_command("reconcile_withdrawals", stdout=StringIO())

        self.assertEqual(replayed, [])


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


@override_settings(XENDIT_SECRET_KEY="xnd_development_test_key")
class CallbackRoutingTests(ThrottleIsolatedTestCase):
    """Callbacks, plus the sweep race. The key is pinned because one test here
    drives the management command, which refuses to run without it."""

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
        result = withdrawal_service.apply_callback(
            self.payload("PENDING_COMPLIANCE_ASSESSMENT")
        )

        self.assertEqual(result.status, WithdrawalStatus.PROCESSING)

    def test_cancelled_releases_the_reserve(self) -> None:
        """CANCELLED is terminal: no money will ever move, so it goes back.

        It used to fall through to "still moving", which left the funds in
        clearing forever — the sweep re-reads PROCESSING rows and would keep
        being told the same terminal answer.
        """
        result = withdrawal_service.apply_callback(self.payload("CANCELLED"))

        self.assertEqual(result.status, WithdrawalStatus.FAILED)
        self.assertEqual(result.failure_code, "CANCELLED")
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("1000000.00")
        )
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_expired_releases_the_reserve(self) -> None:
        result = withdrawal_service.apply_callback(self.payload("EXPIRED"))

        self.assertEqual(result.status, WithdrawalStatus.FAILED)
        self.assertEqual(result.failure_code, "EXPIRED")
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("1000000.00")
        )
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_the_whole_terminal_set_is_recognised(self) -> None:
        """Every terminal failure status reaches `fail`, none falls through."""
        for status in ("FAILED", "REJECTED", "CANCELLED", "EXPIRED"):
            with self.subTest(status=status):
                self.setUp()
                result = withdrawal_service.apply_callback(self.payload(status))
                self.assertEqual(result.status, WithdrawalStatus.FAILED)

    def test_a_repeated_callback_settles_once(self) -> None:
        """Callbacks are retried by the gateway, so settlement must be idempotent."""
        first = withdrawal_service.apply_callback(self.payload("SUCCEEDED"))
        second = withdrawal_service.apply_callback(self.payload("SUCCEEDED"))

        self.assertEqual(first.status, WithdrawalStatus.SUCCEEDED)
        self.assertEqual(second.status, WithdrawalStatus.SUCCEEDED)
        self.assertEqual(
            LedgerTransaction.objects.filter(
                event_type=EventType.WITHDRAWAL_SETTLE
            ).count(),
            1,
        )
        self.assertEqual(global_sum(), Decimal("0.00"))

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

    def test_a_retry_answers_200_with_the_same_withdrawal(self) -> None:
        """201 the first time, 200 for the retry, and the same id both times.

        A client that lost the first response retries; answering 201 with a
        second row would mean a second payout.
        """
        ids = count(1)

        def fake(**kwargs: Any) -> dict[str, Any]:
            payout_id = f"po-{next(ids)}"
            return {**PAYOUT, "payout_id": payout_id, "id": payout_id}

        with patch.object(xendit, "create_payout", side_effect=fake):
            first = self.post("/api/v1/wallet/withdrawals/", body(self.user))
            second = self.post("/api/v1/wallet/withdrawals/", body(self.user))

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(
            json.loads(first.content)["data"]["id"],
            json.loads(second.content)["data"]["id"],
        )
        self.assertEqual(Withdrawal.objects.filter(user=self.user).count(), 1)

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
    """The sweep that catches a payout whose callback never arrived.

    These rows know their payout id — the create call answered and only the
    callback went missing — so the sweep reads the payout rather than replaying
    the request. The replay path is covered by `AmbiguousResolutionTests`.
    """

    def setUp(self) -> None:
        self.user = make_user()
        fund(self.user, "1000000")
        self.withdrawal = request_withdrawal(self.user)
        # Test mode leaves `provider_ref` holding the reference id; a real
        # create call would have replaced it with the payout id.
        Withdrawal.objects.filter(pk=self.withdrawal.pk).update(provider_ref="po-known")
        self.withdrawal.provider_ref = "po-known"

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


@override_settings(XENDIT_MODE="live")
@override_settings(XENDIT_SECRET_KEY="xnd_development_test_key")
class ConcurrentSettlementTests(TransactionTestCase):
    """Two real connections racing to settle the same payout.

    `TestCase` wraps every test in a transaction, so two calls to `settle` there
    run one after the other and the row lock is never contended — a sequential
    pair proves idempotency, which the ledger's own idempotency key already
    guarantees, not concurrency-safety. This class uses `TransactionTestCase`, so
    each thread commits for real, and a barrier so both enter `settle` together.
    """

    def setUp(self) -> None:
        self.user = make_user()
        fund(self.user, "1000000")
        self.withdrawal = request_withdrawal(self.user)
        # A payout id, so the sweep reads the payout rather than replaying the
        # create request; the sentinel path is covered elsewhere.
        Withdrawal.objects.filter(pk=self.withdrawal.pk).update(provider_ref="po-race")
        self.withdrawal.provider_ref = "po-race"

    def _callback_payload(self) -> dict[str, Any]:
        return {
            "event": "v3_payout.succeeded",
            "data": {
                "payout_id": "po-race",
                "reference_id": self.withdrawal.external_id,
                "status": "SUCCEEDED",
            },
        }

    def test_a_callback_and_the_sweep_cannot_settle_twice(self) -> None:
        """Both paths settle the same row at the same moment; one posting results.

        Verified by removing `select_for_update` from `_locked` and re-running:
        both threads then read `processing`, both post, and the loser dies on the
        ledger's unique idempotency key with an `IntegrityError` — so this test
        fails without the lock, and is not merely re-asserting idempotency. With
        the lock, the loser waits and then finds the row already `succeeded`.
        """
        barrier = threading.Barrier(2)
        errors: list[BaseException] = []
        results: list[str] = []

        def via_callback() -> None:
            try:
                barrier.wait(timeout=10)
                withdrawal = withdrawal_service.apply_callback(self._callback_payload())
                results.append(withdrawal.status)
            except BaseException as exc:
                errors.append(exc)
            finally:
                connection.close()

        def via_sweep() -> None:
            try:
                barrier.wait(timeout=10)
                with patch.object(
                    xendit,
                    "fetch_payout",
                    return_value={"payout_id": "po-race", "status": "SUCCEEDED"},
                ):
                    call_command("reconcile_withdrawals", stdout=StringIO())
                results.append("swept")
            except BaseException as exc:
                errors.append(exc)
            finally:
                connection.close()

        threads = [
            threading.Thread(target=via_callback),
            threading.Thread(target=via_sweep),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(errors, [])
        self.assertEqual(len(results), 2)
        self.assertEqual(
            LedgerTransaction.objects.filter(
                event_type=EventType.WITHDRAWAL_SETTLE
            ).count(),
            1,
        )
        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, WithdrawalStatus.SUCCEEDED)
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_two_callbacks_cannot_settle_twice(self) -> None:
        """The gateway retries callbacks up to six times; a duplicate is normal."""
        barrier = threading.Barrier(2)
        errors: list[BaseException] = []

        def callback() -> None:
            try:
                barrier.wait(timeout=10)
                withdrawal_service.apply_callback(self._callback_payload())
            except BaseException as exc:
                errors.append(exc)
            finally:
                connection.close()

        threads = [threading.Thread(target=callback) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(errors, [])
        self.assertEqual(
            LedgerTransaction.objects.filter(
                event_type=EventType.WITHDRAWAL_SETTLE
            ).count(),
            1,
        )
        self.assertEqual(global_sum(), Decimal("0.00"))


@override_settings(XENDIT_MODE="live")
@override_settings(XENDIT_SECRET_KEY="xnd_development_test_key")
class ConcurrentBalanceTests(TransactionTestCase):
    """Two real connections spending the same balance at once.

    Product decision 1 allows a user two *different* withdrawals in flight, so
    the balance guard has to survive concurrency rather than assume one request
    at a time. The pre-check reads the balance outside any transaction; only the
    re-read under the account row lock decides.
    """

    def setUp(self) -> None:
        self.user = make_user()
        # 1 000 000 against two 600 000 withdrawals: exactly one can succeed.
        fund(self.user, "1000000")

    def test_two_withdrawals_cannot_overdraw_the_wallet(self) -> None:
        first = make_bank_account(self.user, account_number="1111111111")
        second = make_bank_account(
            self.user, bank_code="BNI", account_number="2222222222"
        )
        barrier = threading.Barrier(2)
        outcomes: list[str] = []
        errors: list[BaseException] = []
        lock = threading.Lock()

        def attempt(bank_account_id: str) -> None:
            try:
                barrier.wait(timeout=10)
                with patch.object(
                    xendit,
                    "create_payout",
                    return_value={
                        "payout_id": f"po-{bank_account_id}",
                        "status": "ACCEPTED",
                    },
                ):
                    withdrawal_service.request_withdrawal(
                        self.user,
                        {"amount": 600000, "bank_account_id": bank_account_id},
                    )
                with lock:
                    outcomes.append("accepted")
            except ServiceError as exc:
                with lock:
                    outcomes.append(exc.code)
            except BaseException as exc:
                errors.append(exc)
            finally:
                connection.close()

        threads = [
            threading.Thread(target=attempt, args=(str(first.id),)),
            threading.Thread(target=attempt, args=(str(second.id),)),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(errors, [])
        # Exactly one succeeded; the other was refused for lack of funds. Two
        # successes would mean the wallet went negative.
        self.assertEqual(outcomes.count("accepted"), 1)
        self.assertEqual(outcomes.count(ErrorCode.INSUFFICIENT_BALANCE), 1)
        self.assertGreaterEqual(
            balance_for(account_for(self.user)).available, Decimal("0.00")
        )
        self.assertEqual(Withdrawal.objects.filter(user=self.user).count(), 1)
        self.assertEqual(global_sum(), Decimal("0.00"))
