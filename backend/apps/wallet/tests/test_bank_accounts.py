"""Saved bank accounts: validated once, then chosen per withdrawal.

The rules these tests hold:

- The holder name must match the verified legal name **when the account is saved**,
  so a user finds out while they can still fix it rather than after the money is
  reserved.
- `name_checked_by` says `identity`, never `provider`. Recording the stronger claim
  for a string comparison would be the platform asserting a check it never ran.
- Deleting an account does not touch a payout that used it: the withdrawal copied
  the destination when it was created.
- Exactly one account per user is the default, and the database — not only the
  service — holds that invariant. The default is a pre-selection for the
  withdrawal screen; it never moves money on its own.
"""

import json
from typing import Any, cast
from unittest.mock import patch

from django.db import IntegrityError
from django.http import HttpResponse
from rest_framework.test import APIClient

from apps.users.enums import VerificationStatus
from apps.wallet.enums import SUPPORTED_BANKS, NameCheckedBy
from apps.wallet.models import BankAccount
from apps.wallet.selectors import get_user_bank_accounts
from apps.wallet.services import (
    add_bank_account,
    delete_bank_account,
    set_default_bank_account,
    xendit,
)
from apps.wallet.services import withdrawals as withdrawal_service
from apps.wallet.tests.test_withdrawals import (
    LEGAL_NAME,
    PAYOUT,
    fund,
    make_bank_account,
    make_user,
)
from config.errors import ErrorCode, ServiceError
from config.testing import ThrottleIsolatedTestCase

ACCOUNT = {
    "bank_code": "BCA",
    "account_number": "1234567890",
    "account_holder_name": LEGAL_NAME,
}


class AddTests(ThrottleIsolatedTestCase):
    def setUp(self) -> None:
        self.user = make_user()

    def test_a_matching_account_is_saved(self) -> None:
        account = add_bank_account(self.user, ACCOUNT)

        self.assertEqual(account.bank_code, "BCA")
        self.assertEqual(account.account_number, "1234567890")
        self.assertEqual(account.account_holder_name, LEGAL_NAME)

    def test_the_check_is_recorded_as_identity(self) -> None:
        """The weaker of the two claims, and the true one.

        `provider` would mean the bank confirmed the owner of the account number.
        Nothing calls an account-inquiry API, so writing it here would be a claim
        the platform cannot support.
        """
        account = add_bank_account(self.user, ACCOUNT)

        self.assertEqual(account.name_checked_by, NameCheckedBy.IDENTITY)

    def test_a_different_name_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            add_bank_account(
                self.user, {**ACCOUNT, "account_holder_name": "Budi Santosa"}
            )

        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(caught.exception.code, ErrorCode.BANK_ACCOUNT_HOLDER_MISMATCH)
        self.assertEqual(BankAccount.objects.count(), 0)

    def test_case_and_spacing_differences_are_accepted(self) -> None:
        """A bank compares the string; a person would call these a match."""
        account = add_bank_account(
            self.user, {**ACCOUNT, "account_holder_name": "  BUDI   santoso "}
        )

        # Normalized on the way in, so the stored name is the one that will be
        # compared at payout time without carrying stray whitespace.
        self.assertEqual(account.account_holder_name, "BUDI santoso")

    def test_an_unverified_account_cannot_save_a_destination(self) -> None:
        self.user.verification_status = VerificationStatus.UNVERIFIED
        self.user.save()

        with self.assertRaises(ServiceError) as caught:
            add_bank_account(self.user, ACCOUNT)

        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(
            caught.exception.code, ErrorCode.IDENTITY_VERIFICATION_REQUIRED
        )
        self.assertEqual(BankAccount.objects.count(), 0)

    def test_a_verified_account_with_no_identity_on_file_is_refused(self) -> None:
        """Seeded accounts are verified without a submission. Refuse, do not skip."""
        seeded = make_user(verified=True, legal_name=None)

        with self.assertRaises(ServiceError) as caught:
            add_bank_account(seeded, ACCOUNT)

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.IDENTITY_NOT_ON_FILE)

    def test_an_unsupported_bank_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            add_bank_account(self.user, {**ACCOUNT, "bank_code": "NOTABANK"})

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.BANK_UNSUPPORTED)

    def test_the_bank_code_is_stored_uppercase(self) -> None:
        account = add_bank_account(self.user, {**ACCOUNT, "bank_code": "bca"})

        self.assertEqual(account.bank_code, "BCA")

    def test_a_bad_account_number_is_refused(self) -> None:
        for bad in ("abc123", "123", "123456789012345678901", ""):
            with (
                self.subTest(account_number=bad),
                self.assertRaises(ServiceError) as caught,
            ):
                add_bank_account(self.user, {**ACCOUNT, "account_number": bad})

            self.assertEqual(caught.exception.status_code, 400)
            self.assertEqual(
                caught.exception.code, ErrorCode.BANK_ACCOUNT_NUMBER_INVALID
            )

    def test_a_holder_name_too_short_to_be_a_name_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            add_bank_account(self.user, {**ACCOUNT, "account_holder_name": "Al"})

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.BANK_ACCOUNT_HOLDER_INVALID)

    def test_saving_the_same_destination_twice_is_refused(self) -> None:
        """Two identical rows in a picker are two rows a user cannot tell apart."""
        add_bank_account(self.user, ACCOUNT)

        with self.assertRaises(ServiceError) as caught:
            add_bank_account(self.user, ACCOUNT)

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.BANK_ACCOUNT_ALREADY_SAVED)
        self.assertEqual(BankAccount.objects.count(), 1)

    def test_the_same_number_at_two_banks_is_two_accounts(self) -> None:
        """The number is not unique on its own; the bank is part of the identity."""
        add_bank_account(self.user, ACCOUNT)
        add_bank_account(self.user, {**ACCOUNT, "bank_code": "BNI"})

        self.assertEqual(BankAccount.objects.count(), 2)

    def test_the_first_account_is_the_default(self) -> None:
        account = add_bank_account(self.user, ACCOUNT)

        self.assertTrue(account.is_default)

    def test_a_second_account_is_not_the_default(self) -> None:
        """A second save must not silently take over the destination."""
        add_bank_account(self.user, ACCOUNT)
        second = add_bank_account(self.user, {**ACCOUNT, "bank_code": "BNI"})

        self.assertFalse(second.is_default)
        self.assertTrue(BankAccount.objects.get(bank_code="BCA").is_default)

    def test_each_user_gets_their_own_default(self) -> None:
        other = make_user()

        mine = add_bank_account(self.user, ACCOUNT)
        theirs = add_bank_account(other, {**ACCOUNT, "account_number": "9876543210"})

        self.assertTrue(mine.is_default)
        self.assertTrue(theirs.is_default)

    def test_two_users_cannot_share_the_same_destination(self) -> None:
        other = make_user()

        add_bank_account(self.user, ACCOUNT)
        with self.assertRaises(ServiceError) as caught:
            add_bank_account(other, ACCOUNT)

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.BANK_ACCOUNT_IN_USE)


class DefaultTests(ThrottleIsolatedTestCase):
    def setUp(self) -> None:
        self.user = make_user()

    def test_naming_a_default_unsets_the_previous_one(self) -> None:
        first = add_bank_account(self.user, ACCOUNT)
        second = add_bank_account(self.user, {**ACCOUNT, "bank_code": "BNI"})

        set_default_bank_account(self.user, second.id)

        self.assertEqual(
            list(
                BankAccount.objects.filter(user=self.user, is_default=True).values_list(
                    "id", flat=True
                )
            ),
            [second.id],
        )
        first.refresh_from_db()
        self.assertFalse(first.is_default)

    def test_naming_the_current_default_is_idempotent(self) -> None:
        account = add_bank_account(self.user, ACCOUNT)

        set_default_bank_account(self.user, account.id)

        self.assertTrue(BankAccount.objects.get(pk=account.id).is_default)

    def test_someone_elses_account_is_not_found(self) -> None:
        other = make_user()
        account = add_bank_account(other, ACCOUNT)

        with self.assertRaises(ServiceError) as caught:
            set_default_bank_account(self.user, account.id)

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.BANK_ACCOUNT_NOT_FOUND)
        account.refresh_from_db()
        self.assertTrue(account.is_default)

    def test_the_database_refuses_a_second_default(self) -> None:
        """The invariant is a constraint, not a convention the service keeps.

        Written directly, bypassing the service, so this fails if the partial
        unique index is ever dropped.
        """
        add_bank_account(self.user, ACCOUNT)
        second = add_bank_account(self.user, {**ACCOUNT, "bank_code": "BNI"})

        with self.assertRaises(IntegrityError):
            BankAccount.objects.filter(pk=second.pk).update(is_default=True)

    def test_deleting_the_default_leaves_no_default(self) -> None:
        """No promotion: the service must not name a destination nobody picked."""
        add_bank_account(self.user, ACCOUNT)
        second = add_bank_account(self.user, {**ACCOUNT, "bank_code": "BNI"})
        default = BankAccount.objects.get(user=self.user, is_default=True)

        delete_bank_account(self.user, default.id)

        self.assertFalse(
            BankAccount.objects.filter(user=self.user, is_default=True).exists()
        )
        # The remaining account is still saved; it simply is not the default.
        self.assertTrue(BankAccount.objects.filter(pk=second.pk).exists())


class ListTests(ThrottleIsolatedTestCase):
    def setUp(self) -> None:
        self.user = make_user()

    def test_an_account_with_no_destinations_lists_empty(self) -> None:
        self.assertEqual(get_user_bank_accounts(self.user), [])

    def test_only_the_callers_accounts_are_returned(self) -> None:
        other = make_user()
        mine = make_bank_account(self.user)
        make_bank_account(other, account_number="9999999999")

        self.assertEqual(
            [account.id for account in get_user_bank_accounts(self.user)], [mine.id]
        )

    def test_the_newest_is_first(self) -> None:
        first = make_bank_account(self.user, account_number="1111111111")
        second = make_bank_account(self.user, account_number="2222222222")

        self.assertEqual(
            [account.id for account in get_user_bank_accounts(self.user)],
            [second.id, first.id],
        )


class DeleteTests(ThrottleIsolatedTestCase):
    def setUp(self) -> None:
        self.user = make_user()
        fund(self.user, "1000000")

    def test_a_saved_account_can_be_removed(self) -> None:
        account = make_bank_account(self.user)

        delete_bank_account(self.user, account.id)

        self.assertFalse(BankAccount.objects.filter(pk=account.id).exists())

    def test_someone_elses_account_is_not_found(self) -> None:
        other = make_user()
        account = make_bank_account(other)

        with self.assertRaises(ServiceError) as caught:
            delete_bank_account(self.user, account.id)

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.BANK_ACCOUNT_NOT_FOUND)
        self.assertTrue(BankAccount.objects.filter(pk=account.id).exists())

    def test_deleting_leaves_the_payout_that_used_it_intact(self) -> None:
        """The whole reason the destination is copied rather than referenced.

        A user tidying up their saved accounts must not rewrite where money
        already went, and a payout must stay readable after the account is gone.
        """
        account = make_bank_account(self.user)
        with patch.object(xendit, "create_payout", return_value=PAYOUT):
            withdrawal, _created = withdrawal_service.request_withdrawal(
                self.user, {"amount": 100000, "bank_account_id": str(account.id)}
            )
        withdrawal_service.fail(withdrawal.id, code="TEST")

        delete_bank_account(self.user, account.id)

        withdrawal.refresh_from_db()
        self.assertIsNone(getattr(withdrawal, "bank_account_id", None))
        self.assertEqual(withdrawal.bank_code, "BCA")
        self.assertEqual(withdrawal.account_number, "1234567890")
        self.assertEqual(withdrawal.account_holder_name, LEGAL_NAME)

    def test_editing_the_saved_account_cannot_change_a_past_payout(self) -> None:
        account = make_bank_account(self.user)
        with patch.object(xendit, "create_payout", return_value=PAYOUT):
            withdrawal, _created = withdrawal_service.request_withdrawal(
                self.user, {"amount": 100000, "bank_account_id": str(account.id)}
            )

        account.account_number = "9999999999"
        account.save()

        withdrawal.refresh_from_db()
        self.assertEqual(withdrawal.account_number, "1234567890")


class EndpointTests(ThrottleIsolatedTestCase):
    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user()
        self.api.force_authenticate(self.user)

    def post(self, data: dict[str, Any]) -> HttpResponse:
        return cast(
            HttpResponse,
            self.api.post("/api/v1/wallet/bank-accounts/", data, format="json"),
        )

    def test_saving_requires_authentication(self) -> None:
        self.api.force_authenticate(None)

        self.assertEqual(self.post(ACCOUNT).status_code, 401)

    def test_saving_returns_the_account_with_a_masked_number(self) -> None:
        response = self.post(ACCOUNT)

        self.assertEqual(response.status_code, 201)
        data = json.loads(response.content)["data"]
        self.assertEqual(data["bank_code"], "BCA")
        self.assertEqual(data["bank_short_name"], "Bank BCA")
        self.assertEqual(data["bank_full_name"], "PT Bank Central Asia Tbk")
        self.assertEqual(data["account_number"], "******7890")
        self.assertEqual(data["account_number_full"], "1234567890")
        self.assertEqual(data["name_checked_by"], "identity")
        self.assertTrue(data["is_default"])

    def test_a_mismatched_name_answers_403(self) -> None:
        response = self.post({**ACCOUNT, "account_holder_name": "Someone Else"})

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.BANK_ACCOUNT_HOLDER_MISMATCH,
        )

    def test_a_duplicate_answers_409(self) -> None:
        self.post(ACCOUNT)

        response = self.post(ACCOUNT)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.BANK_ACCOUNT_ALREADY_SAVED,
        )

    def test_the_list_returns_the_callers_accounts(self) -> None:
        self.post(ACCOUNT)

        response = cast(HttpResponse, self.api.get("/api/v1/wallet/bank-accounts/"))

        self.assertEqual(response.status_code, 200)
        results = json.loads(response.content)["data"]["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["account_number"], "******7890")
        self.assertEqual(results[0]["account_number_full"], "1234567890")

    def test_deleting_returns_the_id(self) -> None:
        created = json.loads(self.post(ACCOUNT).content)["data"]

        response = cast(
            HttpResponse,
            self.api.delete(f"/api/v1/wallet/bank-accounts/{created['id']}/"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content)["data"]["id"], created["id"])
        self.assertFalse(BankAccount.objects.exists())

    def test_deleting_someone_elses_account_answers_404(self) -> None:
        other = make_user()
        account = make_bank_account(other)

        response = cast(
            HttpResponse, self.api.delete(f"/api/v1/wallet/bank-accounts/{account.id}/")
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.BANK_ACCOUNT_NOT_FOUND,
        )

    def test_naming_a_default_moves_it(self) -> None:
        first = json.loads(self.post(ACCOUNT).content)["data"]
        second = json.loads(self.post({**ACCOUNT, "bank_code": "BNI"}).content)["data"]

        response = cast(
            HttpResponse,
            self.api.patch(f"/api/v1/wallet/bank-accounts/{second['id']}/default/"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(json.loads(response.content)["data"]["is_default"])

        rows = json.loads(
            cast(HttpResponse, self.api.get("/api/v1/wallet/bank-accounts/")).content
        )["data"]["results"]
        defaults = [row["id"] for row in rows if row["is_default"]]
        self.assertEqual(defaults, [second["id"]])
        self.assertNotEqual(first["id"], second["id"])

    def test_clearing_the_default_keeps_the_account(self) -> None:
        account = json.loads(self.post(ACCOUNT).content)["data"]

        response = cast(
            HttpResponse,
            self.api.patch(
                f"/api/v1/wallet/bank-accounts/{account['id']}/default/",
                {"is_default": False},
                format="json",
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(json.loads(response.content)["data"]["is_default"])
        self.assertTrue(BankAccount.objects.filter(pk=account["id"]).exists())

    def test_naming_someone_elses_account_answers_404(self) -> None:
        theirs = make_bank_account(make_user())

        response = cast(
            HttpResponse,
            self.api.patch(f"/api/v1/wallet/bank-accounts/{theirs.id}/default/"),
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.BANK_ACCOUNT_NOT_FOUND,
        )
        theirs.refresh_from_db()
        self.assertFalse(theirs.is_default)

    def test_naming_a_default_requires_authentication(self) -> None:
        created = json.loads(self.post(ACCOUNT).content)["data"]
        self.api.force_authenticate(None)

        response = cast(
            HttpResponse,
            self.api.patch(f"/api/v1/wallet/bank-accounts/{created['id']}/default/"),
        )

        self.assertEqual(response.status_code, 401)

    def test_the_bank_directory_is_the_supported_set(self) -> None:
        response = cast(HttpResponse, self.api.get("/api/v1/wallet/banks/"))

        self.assertEqual(response.status_code, 200)
        rows = json.loads(response.content)["data"]["results"]
        self.assertEqual({row["bank_code"] for row in rows}, set(SUPPORTED_BANKS))
        self.assertEqual(set(rows[0]), {"bank_code", "short_name", "full_name"})

    def test_an_unknown_id_answers_404(self) -> None:
        response = cast(
            HttpResponse,
            self.api.delete(
                "/api/v1/wallet/bank-accounts/00000000-0000-4000-8000-000000000000/"
            ),
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.BANK_ACCOUNT_NOT_FOUND,
        )
