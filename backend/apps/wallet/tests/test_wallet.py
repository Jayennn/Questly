"""The ledger: balances are derived, transactions balance, credits are idempotent."""

import json
from decimal import Decimal
from io import StringIO
from itertools import count
from typing import cast

from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.test import TestCase
from rest_framework.test import APIClient

from apps.users.models import User
from apps.wallet.enums import EntryDirection
from apps.wallet.models import LedgerAccount, LedgerEntry, LedgerTransaction
from apps.wallet.services import (
    Entry,
    account_for,
    balance_for,
    credit,
    external_account,
    post,
    wallet_for,
)
from config.errors import ErrorCode, ServiceError

PASSWORD = "Password123!"


_SEQUENCE = count(1)


def make_user(email: str | None = None) -> User:
    """A user with unique identifiers.

    Email and phone are unique in the schema, so a fixed literal would let each
    test create exactly one user.
    """
    index = next(_SEQUENCE)
    return User.objects.create(
        username=f"holder{index}",
        email=email or f"holder{index}@questly.app",
        phone_number=f"+62812345{index:05d}",
        password=make_password(PASSWORD),
        is_email_verified=True,
    )


class WalletCreationTests(TestCase):
    def test_a_wallet_is_created_on_first_use(self) -> None:
        user = make_user()

        wallet = wallet_for(user)

        self.assertEqual(wallet.user.id, user.id)

    def test_asking_twice_returns_the_same_wallet(self) -> None:
        user = make_user()

        self.assertEqual(wallet_for(user).id, wallet_for(user).id)

    def test_a_user_holds_exactly_one_available_account(self) -> None:
        user = make_user()

        first = account_for(user)
        second = account_for(user)

        self.assertEqual(first.id, second.id)
        self.assertEqual(
            LedgerAccount.objects.filter(user=user).count(),
            1,
        )


class BalanceTests(TestCase):
    def setUp(self) -> None:
        self.user = make_user()

    def test_a_new_wallet_has_a_zero_balance(self) -> None:
        balance = balance_for(account_for(self.user))

        self.assertEqual(balance.available, Decimal("0.00"))
        self.assertEqual(balance.entry_count, 0)
        self.assertIsNone(balance.from_seq)

    def test_a_credit_increases_the_balance(self) -> None:
        credit(self.user, Decimal("50000"), idempotency_key="top_up:1")

        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("50000.00")
        )

    def test_the_balance_is_the_sum_of_entries_not_a_stored_number(self) -> None:
        credit(self.user, Decimal("50000"), idempotency_key="top_up:1")
        credit(self.user, Decimal("25000"), idempotency_key="top_up:2")

        account = account_for(self.user)
        self.assertEqual(LedgerEntry.objects.filter(account=account).count(), 2)
        self.assertEqual(balance_for(account).available, Decimal("75000.00"))

    def test_the_ledger_range_reports_the_entries_it_used(self) -> None:
        credit(self.user, Decimal("50000"), idempotency_key="top_up:1")

        balance = balance_for(account_for(self.user))

        self.assertEqual(balance.entry_count, 1)
        self.assertEqual(balance.from_seq, balance.to_seq)

    def test_held_funds_are_reported_as_zero_not_absent(self) -> None:
        balance = balance_for(account_for(self.user))

        self.assertEqual(balance.held, Decimal("0.00"))


class PostingTests(TestCase):
    def setUp(self) -> None:
        self.user = make_user()
        self.account = account_for(self.user)

    def test_an_unbalanced_transaction_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            post(
                event_type="top_up",
                idempotency_key="bad:1",
                entries=[
                    Entry(
                        account=self.account,
                        direction=EntryDirection.CREDIT,
                        amount=Decimal("100"),
                    )
                ],
            )

        self.assertEqual(caught.exception.code, ErrorCode.LEDGER_INVARIANT_VIOLATED)
        self.assertEqual(caught.exception.message, "A ledger invariant was violated")
        self.assertEqual(LedgerTransaction.objects.count(), 0)

    def test_a_zero_amount_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            post(
                event_type="top_up",
                idempotency_key="bad:2",
                entries=[
                    Entry(
                        account=external_account(),
                        direction=EntryDirection.DEBIT,
                        amount=Decimal("0"),
                    ),
                    Entry(
                        account=self.account,
                        direction=EntryDirection.CREDIT,
                        amount=Decimal("0"),
                    ),
                ],
            )

        self.assertEqual(caught.exception.code, ErrorCode.LEDGER_INVARIANT_VIOLATED)

    def test_posting_the_same_key_twice_writes_one_transaction(self) -> None:
        first = credit(self.user, Decimal("50000"), idempotency_key="top_up:same")
        second = credit(self.user, Decimal("50000"), idempotency_key="top_up:same")

        self.assertEqual(first.id, second.id)
        self.assertEqual(LedgerTransaction.objects.count(), 1)
        self.assertEqual(balance_for(self.account).available, Decimal("50000.00"))

    def test_every_transaction_has_equal_debits_and_credits(self) -> None:
        credit(self.user, Decimal("50000"), idempotency_key="top_up:1")

        for journal in LedgerTransaction.objects.all():
            entries = journal.entries.all()
            debits = sum(
                e.amount for e in entries if e.direction == EntryDirection.DEBIT
            )
            credits = sum(
                e.amount for e in entries if e.direction == EntryDirection.CREDIT
            )
            self.assertEqual(debits, credits, f"transaction {journal.id} is unbalanced")

    def test_an_entry_amount_must_be_positive(self) -> None:
        journal = credit(self.user, Decimal("50000"), idempotency_key="top_up:1")

        with self.assertRaises(IntegrityError), transaction.atomic():
            LedgerEntry.objects.create(
                transaction=journal,
                account=self.account,
                direction=EntryDirection.CREDIT,
                amount=Decimal("-1"),
            )


class WalletEndpointTests(TestCase):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user()
        self.authenticate()

    def post(self, path: str, data: dict) -> HttpResponse:
        # rest_framework ships no type stubs, so the client methods resolve to a
        # union that includes the RequestFactory return type.
        return cast(HttpResponse, self.api.post(path, data, format="json"))

    def authenticate(self) -> None:
        response = self.post(
            "/api/v1/auth/login/",
            {"email": self.user.email, "password": PASSWORD},
        )
        access = self.body(response)["data"]["tokens"]["access"]
        self.api.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    def get(self, path: str) -> HttpResponse:
        return cast(HttpResponse, self.api.get(path))

    def body(self, response: HttpResponse) -> dict:
        return cast(dict, json.loads(response.content))

    def test_requires_authentication(self) -> None:
        self.api.credentials()

        self.assertEqual(self.get("/api/v1/wallet/").status_code, 401)

    def test_reports_a_zero_balance_for_a_new_account(self) -> None:
        response = self.get("/api/v1/wallet/")

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["available_balance"], "0.00")
        self.assertEqual(data["held_balance"], "0.00")
        self.assertEqual(data["total_balance"], "0.00")
        self.assertEqual(data["currency"], "IDR")
        self.assertEqual(data["ledger_range"]["entry_count"], 0)

    def test_reports_a_balance_after_a_credit(self) -> None:
        credit(self.user, Decimal("50000"), idempotency_key="top_up:1")

        data = self.body(self.get("/api/v1/wallet/"))["data"]

        self.assertEqual(data["available_balance"], "50000.00")
        self.assertEqual(data["total_balance"], "50000.00")

    def test_the_balance_is_a_string_not_a_float(self) -> None:
        # A JSON number would let a client round it differently from the ledger.
        credit(self.user, Decimal("50000"), idempotency_key="top_up:1")

        data = self.body(self.get("/api/v1/wallet/"))["data"]

        self.assertIsInstance(data["available_balance"], str)

    def test_the_statement_is_empty_for_a_new_account(self) -> None:
        response = self.get("/api/v1/wallet/transactions/")

        self.assertEqual(response.status_code, 200)
        data = self.body(response)["data"]
        self.assertEqual(data["count"], 0)
        self.assertEqual(data["results"], [])

    def test_the_statement_lists_entries_with_a_running_balance(self) -> None:
        credit(self.user, Decimal("50000"), idempotency_key="top_up:1")
        credit(self.user, Decimal("25000"), idempotency_key="top_up:2")

        data = self.body(self.get("/api/v1/wallet/transactions/"))["data"]

        self.assertEqual(data["count"], 2)
        # Newest first: the most recent row carries the final balance.
        self.assertEqual(data["results"][0]["balance_after"], "75000.00")
        self.assertEqual(data["results"][1]["balance_after"], "50000.00")

    def test_the_statement_paginates(self) -> None:
        for index in range(3):
            credit(self.user, Decimal("1000"), idempotency_key=f"top_up:{index}")

        data = self.body(self.get("/api/v1/wallet/transactions/?page_size=2"))["data"]

        self.assertEqual(data["count"], 3)
        self.assertEqual(len(data["results"]), 2)

    def test_a_page_past_the_end_is_not_found(self) -> None:
        credit(self.user, Decimal("1000"), idempotency_key="top_up:1")

        response = self.get("/api/v1/wallet/transactions/?page=99")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.body(response)["error"]["code"], ErrorCode.PAGE_OUT_OF_RANGE
        )

    def test_one_users_statement_never_shows_anothers(self) -> None:
        other = make_user("other@questly.app")
        credit(other, Decimal("999999"), idempotency_key="top_up:other")
        credit(self.user, Decimal("1000"), idempotency_key="top_up:mine")

        data = self.body(self.get("/api/v1/wallet/transactions/"))["data"]

        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["amount"], "1000.00")


class CreditCommandTests(TestCase):
    def setUp(self) -> None:
        self.user = make_user()
        self.out = StringIO()

    def run_credit(self, *args: str) -> str:
        call_command("credit_wallet", *args, stdout=self.out)
        return self.out.getvalue()

    def test_credits_an_account(self) -> None:
        output = self.run_credit(self.user.email, "50000")

        self.assertIn("Credited 50000", output)
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("50000.00")
        )

    def test_reusing_a_reference_credits_nothing_twice(self) -> None:
        self.run_credit(self.user.email, "50000", "--reference", "invoice-1")
        self.run_credit(self.user.email, "50000", "--reference", "invoice-1")

        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("50000.00")
        )

    def test_a_reused_reference_says_nothing_changed(self) -> None:
        self.run_credit(self.user.email, "50000", "--reference", "invoice-1")

        self.out = StringIO()
        output = self.run_credit(self.user.email, "50000", "--reference", "invoice-1")

        # Saying "Credited" for a no-op would make an operator believe the
        # balance moved when it did not.
        self.assertIn("Already credited", output)
        self.assertNotIn("Credited 50000", output)

    def test_an_unknown_email_is_refused(self) -> None:
        with self.assertRaises(CommandError):
            self.run_credit("nobody@questly.app", "50000")

    def test_a_non_numeric_amount_is_refused(self) -> None:
        with self.assertRaises(CommandError):
            self.run_credit(self.user.email, "fifty thousand")

    def test_a_zero_amount_is_refused(self) -> None:
        with self.assertRaises(CommandError):
            self.run_credit(self.user.email, "0")
