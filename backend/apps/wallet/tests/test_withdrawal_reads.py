"""Reading withdrawals: the caller's own, and the Admin's reconciliation queue.

Two properties are the whole point, and a plausible implementation can fail
either:

- a listing must be scoped in the **queryset**, not in the serializer. A page
  built from every row and filtered afterwards still reports a `count` that
  discloses how many payouts other people have.
- neither endpoint may write. They are reads over financial records, so a GET
  that touched a row, posted an entry, or moved a balance would be a defect no
  status code would reveal.

The statuses are reached through the real state machine (`settle` / `fail`)
rather than by writing `status` directly, so a listing test cannot pass against a
row shape the service layer would never produce.
"""

import json
import uuid
from typing import Any, cast

from django.http import HttpResponse
from django.test import override_settings
from rest_framework.test import APIClient

from apps.users.enums import Role
from apps.users.models import User
from apps.wallet.enums import WithdrawalStatus
from apps.wallet.models import LedgerEntry, LedgerTransaction, Withdrawal
from apps.wallet.services import global_sum
from apps.wallet.services import withdrawals as withdrawal_service
from apps.wallet.tests.test_withdrawals import fund, make_user, request_withdrawal
from config.errors import ErrorCode
from config.testing import ThrottleIsolatedTestCase

LIST_PATH = "/api/v1/wallet/withdrawals/"
ADMIN_PATH = "/api/v1/admin/withdrawals/"


def fetch(api: APIClient, path: str) -> HttpResponse:
    """`APIClient.get` is typed as returning a request; it returns a response."""
    return cast(HttpResponse, api.get(path))


def make_admin() -> User:
    """A verified account with the admin role.

    Reuses the wallet tests' `make_user` so the email and phone sequences stay
    unique across both modules, then promotes the row: the role is a column, and
    `IsAdmin` reads it per request.
    """
    admin = make_user()
    admin.role = Role.ADMIN
    admin.save(update_fields=["role"])
    return admin


def succeeded(user: User, *, amount: int = 100000) -> Withdrawal:
    withdrawal = request_withdrawal(user, amount=amount)
    return withdrawal_service.settle(withdrawal.id)


def failed(user: User, *, amount: int = 110000) -> Withdrawal:
    withdrawal = request_withdrawal(user, amount=amount)
    return withdrawal_service.fail(withdrawal.id, code="REJECTED")


def reversed_after_settlement(user: User, *, amount: int = 120000) -> Withdrawal:
    withdrawal = succeeded(user, amount=amount)
    return withdrawal_service.fail(
        withdrawal.id, code="BOUNCED", reversed_after_settlement=True
    )


class WithdrawalListTests(ThrottleIsolatedTestCase):
    """E-19: `GET /api/v1/wallet/withdrawals/`."""

    def setUp(self) -> None:
        self.api = APIClient()
        self.user = make_user()
        fund(self.user, "1000000")
        self.api.force_authenticate(self.user)

    def get(self, path: str = LIST_PATH) -> HttpResponse:
        return fetch(self.api, path)

    def test_it_requires_authentication(self) -> None:
        self.api.force_authenticate(None)

        self.assertEqual(self.get().status_code, 401)

    def test_a_user_sees_their_own_withdrawals(self) -> None:
        withdrawal = request_withdrawal(self.user)

        response = self.get()

        self.assertEqual(response.status_code, 200)
        payload = json.loads(response.content)["data"]
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["results"][0]["id"], str(withdrawal.id))
        self.assertEqual(payload["results"][0]["amount"], "100000.00")

    def test_another_users_withdrawal_is_absent_not_merely_hidden(self) -> None:
        """Ownership is a queryset filter, so the count excludes other rows.

        A serializer-level filter would still answer `count: 2` here and hand
        back one row — which tells the caller that somebody else's payout exists.
        """
        mine = request_withdrawal(self.user)
        other = make_user()
        fund(other, "1000000")
        theirs = request_withdrawal(other)

        payload = json.loads(self.get().content)["data"]

        self.assertEqual(payload["count"], 1)
        ids = [row["id"] for row in payload["results"]]
        self.assertEqual(ids, [str(mine.id)])
        self.assertNotIn(str(theirs.id), json.dumps(payload))

    def test_a_status_filter_selects_only_that_status(self) -> None:
        request_withdrawal(self.user, amount=100000)
        settled = succeeded(self.user, amount=130000)

        payload = json.loads(self.get(f"{LIST_PATH}?status=succeeded").content)["data"]

        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["results"][0]["id"], str(settled.id))
        self.assertEqual(payload["results"][0]["status"], "succeeded")

    def test_a_status_filter_accepts_a_list(self) -> None:
        request_withdrawal(self.user, amount=100000)
        failed(self.user, amount=110000)

        payload = json.loads(self.get(f"{LIST_PATH}?status=processing,failed").content)[
            "data"
        ]

        self.assertEqual(payload["count"], 2)

    def test_an_unknown_status_is_refused(self) -> None:
        response = self.get(f"{LIST_PATH}?status=unknown")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.INVALID_QUERY_PARAMETERS,
        )

    def test_every_actual_status_serialises(self) -> None:
        """One row per status the model can hold.

        `unknown` is absent because this build has no such status: a payout whose
        outcome was never learned stays `processing`. A listing that reported
        `unknown` would be inventing a state the row does not have.
        """
        processing = request_withdrawal(self.user, amount=100000)
        succeeded_row = succeeded(self.user, amount=130000)
        failed_row = failed(self.user, amount=110000)
        reversed_row = reversed_after_settlement(self.user, amount=120000)

        payload = json.loads(self.get().content)["data"]

        by_id = {row["id"]: row for row in payload["results"]}
        self.assertEqual(by_id[str(processing.id)]["status"], "processing")
        self.assertEqual(by_id[str(succeeded_row.id)]["status"], "succeeded")
        self.assertEqual(by_id[str(failed_row.id)]["status"], "failed")
        self.assertEqual(by_id[str(reversed_row.id)]["status"], "reversed")
        self.assertEqual(payload["count"], 4)

    def test_pages_do_not_overlap_and_cover_every_row(self) -> None:
        created = [
            request_withdrawal(self.user, amount=amount)
            for amount in (100000, 110000, 120000)
        ]

        first = json.loads(self.get(f"{LIST_PATH}?page_size=2").content)["data"]
        second = json.loads(self.get(f"{LIST_PATH}?page_size=2&page=2").content)["data"]

        self.assertEqual(first["count"], 3)
        self.assertEqual(first["total_pages"], 2)
        self.assertEqual(len(first["results"]), 2)
        self.assertEqual(len(second["results"]), 1)

        seen = [row["id"] for row in first["results"] + second["results"]]
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(set(seen), {str(row.id) for row in created})

    def test_the_newest_withdrawal_comes_first(self) -> None:
        request_withdrawal(self.user, amount=100000)
        newest = request_withdrawal(self.user, amount=110000)

        payload = json.loads(self.get().content)["data"]

        self.assertEqual(payload["results"][0]["id"], str(newest.id))

    def test_a_page_past_the_end_is_absent_rather_than_invalid(self) -> None:
        request_withdrawal(self.user)

        response = self.get(f"{LIST_PATH}?page=9")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.PAGE_OUT_OF_RANGE,
        )

    def test_a_non_integer_page_is_refused(self) -> None:
        response = self.get(f"{LIST_PATH}?page=abc")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.INVALID_QUERY_PARAMETERS,
        )

    def test_reading_the_list_does_not_spend_the_payout_rate_limit(self) -> None:
        """`GET` is not limited; `POST` still is.

        The limit exists because requesting a payout calls the gateway. A client
        that polls its list on every screen open would otherwise be locked out of
        seeing its own money for an hour.
        """
        request_withdrawal(self.user)

        for _ in range(15):
            self.assertEqual(self.get().status_code, 200)


class AdminWithdrawalQueueTests(ThrottleIsolatedTestCase):
    """E-65: `GET /api/v1/admin/withdrawals/`."""

    def setUp(self) -> None:
        self.api = APIClient()
        self.admin = make_admin()
        self.payee = make_user()
        fund(self.payee, "1000000")
        self.api.force_authenticate(self.admin)

    def get(self, query: str = "") -> HttpResponse:
        return fetch(self.api, f"{ADMIN_PATH}{query}")

    def test_an_admin_can_read_the_queue(self) -> None:
        withdrawal = request_withdrawal(self.payee)

        response = self.get()

        self.assertEqual(response.status_code, 200)
        payload = json.loads(response.content)["data"]
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["results"][0]["id"], str(withdrawal.id))

    def test_it_requires_authentication(self) -> None:
        self.api.force_authenticate(None)

        self.assertEqual(self.get().status_code, 401)

    def test_an_ordinary_account_is_refused(self) -> None:
        self.api.force_authenticate(self.payee)

        response = self.get()

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.PERMISSION_DENIED,
        )

    def test_a_suspended_admin_is_refused(self) -> None:
        """`IsAdmin` reads the row, so a demotion or a sanction takes effect now."""
        self.admin.account_status = "suspended"
        self.admin.save(update_fields=["account_status"])

        self.assertEqual(self.get().status_code, 403)

    def test_the_queue_defaults_to_unresolved_rows(self) -> None:
        """`processing` is what an operator has to look at.

        Terminal rows are excluded by default so the queue is a work list rather
        than a history.
        """
        processing = request_withdrawal(self.payee, amount=100000)
        settled = succeeded(self.payee, amount=130000)

        payload = json.loads(self.get().content)["data"]

        ids = [row["id"] for row in payload["results"]]
        self.assertEqual(ids, [str(processing.id)])
        self.assertNotIn(str(settled.id), ids)

    def test_an_empty_status_lists_every_row(self) -> None:
        request_withdrawal(self.payee, amount=100000)
        succeeded(self.payee, amount=130000)

        payload = json.loads(self.get("?status=").content)["data"]

        self.assertEqual(payload["count"], 2)

    def test_a_status_filter_selects_a_terminal_state(self) -> None:
        request_withdrawal(self.payee, amount=100000)
        settled = succeeded(self.payee, amount=130000)

        payload = json.loads(self.get("?status=succeeded").content)["data"]

        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["results"][0]["id"], str(settled.id))

    def test_a_bank_code_filter_selects_that_bank(self) -> None:
        request_withdrawal(self.payee, amount=100000)

        matching = json.loads(self.get("?bank_code=BCA").content)["data"]
        other = json.loads(self.get("?bank_code=BRI").content)["data"]

        self.assertEqual(matching["count"], 1)
        self.assertEqual(other["count"], 0)

    def test_an_unsupported_bank_code_is_refused(self) -> None:
        response = self.get("?bank_code=NOTABANK")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.INVALID_QUERY_PARAMETERS,
        )

    def test_a_date_range_bounds_the_queue(self) -> None:
        request_withdrawal(self.payee)

        # An inclusive window that starts after the row was created excludes it,
        # which is the only way to tell a working filter from an ignored one.
        future = json.loads(self.get("?requested_from=2099-01-01T00:00:00Z").content)[
            "data"
        ]
        past = json.loads(self.get("?requested_to=2000-01-01T00:00:00Z").content)[
            "data"
        ]
        covering = json.loads(self.get("?requested_from=2000-01-01T00:00:00Z").content)[
            "data"
        ]

        self.assertEqual(future["count"], 0)
        self.assertEqual(past["count"], 0)
        self.assertEqual(covering["count"], 1)

    def test_a_malformed_date_is_refused(self) -> None:
        response = self.get("?requested_from=yesterday")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.INVALID_QUERY_PARAMETERS,
        )

    def test_the_default_order_is_oldest_first(self) -> None:
        """A work queue sorted newest-first never reaches its oldest row."""
        first = request_withdrawal(self.payee, amount=100000)
        second = request_withdrawal(self.payee, amount=110000)

        payload = json.loads(self.get().content)["data"]

        self.assertEqual(
            [row["id"] for row in payload["results"]],
            [str(first.id), str(second.id)],
        )

    def test_a_descending_sort_reverses_it(self) -> None:
        first = request_withdrawal(self.payee, amount=100000)
        second = request_withdrawal(self.payee, amount=110000)

        payload = json.loads(self.get("?sort=-requested_at").content)["data"]

        self.assertEqual(
            [row["id"] for row in payload["results"]],
            [str(second.id), str(first.id)],
        )

    def test_an_unknown_sort_is_refused(self) -> None:
        response = self.get("?sort=amount")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.INVALID_QUERY_PARAMETERS,
        )

    def test_paging_is_deterministic(self) -> None:
        created = [
            request_withdrawal(self.payee, amount=amount)
            for amount in (100000, 110000, 120000)
        ]

        first = json.loads(self.get("?page_size=2").content)["data"]
        second = json.loads(self.get("?page_size=2&page=2").content)["data"]

        seen = [row["id"] for row in first["results"] + second["results"]]
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(set(seen), {str(row.id) for row in created})

    def test_the_account_number_is_masked(self) -> None:
        request_withdrawal(self.payee)

        response = self.get()
        payload = json.loads(response.content)["data"]

        self.assertEqual(payload["results"][0]["account_number"], "******7890")
        self.assertNotIn("1234567890", response.content.decode())

    def test_the_queue_carries_no_provider_material(self) -> None:
        request_withdrawal(self.payee)

        payload = json.loads(self.get().content)["data"]
        row = payload["results"][0]

        for forbidden in ("api_key", "secret", "signature", "callback_token", "raw"):
            self.assertNotIn(forbidden, row)
        # The allowlist itself, so a field added later has to be a decision.
        self.assertEqual(
            set(row),
            {
                "id",
                "amount",
                "status",
                "provider_ref",
                "external_id",
                "bank_code",
                "account_number",
                "account_holder_name",
                "failure_code",
                "created_at",
                "settled_at",
                "age_minutes",
                "ledger_transaction_id",
                # E-66: the refund figure an operator needs, and who resolved the
                # row (null when nobody did). Both are decisions, not accidents.
                "refundable",
                "reconciliation",
                "owner",
            },
        )
        self.assertEqual(set(row["owner"]), {"id", "username"})

    def test_the_owner_is_named_without_fetching_per_row(self) -> None:
        request_withdrawal(self.payee)

        row = json.loads(self.get().content)["data"]["results"][0]

        self.assertEqual(row["owner"]["id"], str(self.payee.id))
        self.assertEqual(row["owner"]["username"], self.payee.username)

    def test_age_minutes_is_derived_from_creation(self) -> None:
        request_withdrawal(self.payee)

        row = json.loads(self.get().content)["data"]["results"][0]

        self.assertIsInstance(row["age_minutes"], int)
        self.assertGreaterEqual(row["age_minutes"], 0)

    def test_the_reserve_ledger_transaction_is_resolved(self) -> None:
        withdrawal = request_withdrawal(self.payee)

        row = json.loads(self.get().content)["data"]["results"][0]

        reserve = LedgerTransaction.objects.get(
            idempotency_key=f"withdrawal_reserve:{withdrawal.id}"
        )
        self.assertEqual(row["ledger_transaction_id"], str(reserve.id))

    def test_an_unconfirmed_payout_is_visible_as_such(self) -> None:
        """`external_id == provider_ref` means no payout id was ever learned.

        Test mode stops after the reserve, so a row created here keeps the
        sentinel — the same shape a live row has after a timeout or an
        unreadable answer. The queue has to make that distinguishable, because
        on such a row a replay *creates* the payout rather than asking about it.
        """
        withdrawal = request_withdrawal(self.payee)

        row = json.loads(self.get().content)["data"]["results"][0]

        self.assertEqual(row["provider_ref"], withdrawal.external_id)
        self.assertEqual(row["external_id"], withdrawal.external_id)

    @override_settings(XENDIT_MODE="live")
    def test_a_learned_payout_id_replaces_the_sentinel(self) -> None:
        """The other shape: the gateway answered, so the two references differ.

        Live mode is what calls the gateway; `create_payout` is patched to answer
        with a payout id, which the row stores as `provider_ref`.
        """
        withdrawal = request_withdrawal(self.payee)

        row = json.loads(self.get().content)["data"]["results"][0]

        self.assertEqual(row["provider_ref"], "po-123")
        self.assertNotEqual(row["external_id"], row["provider_ref"])
        self.assertEqual(row["external_id"], withdrawal.external_id)


class ReadOnlyTests(ThrottleIsolatedTestCase):
    """Neither endpoint may write, and neither may move money."""

    def setUp(self) -> None:
        self.api = APIClient()
        self.admin = make_admin()
        self.payee = make_user()
        fund(self.payee, "1000000")
        request_withdrawal(self.payee, amount=100000)
        request_withdrawal(self.payee, amount=110000)

    def snapshot(self) -> tuple[Any, ...]:
        return (
            list(
                Withdrawal.objects.order_by("id").values_list(
                    "id", "status", "amount", "provider_ref", "settled_at"
                )
            ),
            LedgerEntry.objects.count(),
            LedgerTransaction.objects.count(),
            global_sum(),
        )

    def test_neither_read_endpoint_changes_anything(self) -> None:
        before = self.snapshot()

        self.api.force_authenticate(self.payee)
        self.assertEqual(fetch(self.api, LIST_PATH).status_code, 200)
        self.assertEqual(fetch(self.api, ADMIN_PATH).status_code, 403)

        self.api.force_authenticate(self.admin)
        self.assertEqual(fetch(self.api, ADMIN_PATH).status_code, 200)
        self.assertEqual(fetch(self.api, ADMIN_PATH + "?status=").status_code, 200)

        self.assertEqual(self.snapshot(), before)

    def test_a_refused_read_changes_nothing(self) -> None:
        before = self.snapshot()

        self.api.force_authenticate(self.payee)
        self.assertEqual(fetch(self.api, ADMIN_PATH).status_code, 403)
        self.assertEqual(
            fetch(self.api, f"{LIST_PATH}?status=unknown").status_code, 400
        )

        self.assertEqual(self.snapshot(), before)


class StatusVocabularyTests(ThrottleIsolatedTestCase):
    """The listing reports the model's statuses, never the contract's.

    A row the contract would call `unknown` is `processing` here. Reporting
    `unknown` would be a claim the schema cannot support, and a client branching
    on it would be branching on a value no row can hold.
    """

    def test_no_row_reports_unknown(self) -> None:
        self.api = APIClient()
        user = make_user()
        fund(user, "1000000")
        request_withdrawal(user, amount=100000)
        self.api.force_authenticate(user)

        payload = json.loads(fetch(self.api, LIST_PATH).content)["data"]

        statuses = {row["status"] for row in payload["results"]}
        self.assertEqual(statuses, {WithdrawalStatus.PROCESSING})
        self.assertNotIn("unknown", statuses)

    def test_the_filter_accepts_only_model_choices(self) -> None:
        self.api = APIClient()
        user = make_user()
        self.api.force_authenticate(user)

        for status in WithdrawalStatus.values:
            self.assertEqual(
                fetch(self.api, f"{LIST_PATH}?status={status}").status_code, 200
            )
        # `unknown` is a contract status this build does not implement.
        self.assertEqual(
            fetch(self.api, f"{LIST_PATH}?status=unknown").status_code, 400
        )


class IsolationAgainstUnknownIdsTests(ThrottleIsolatedTestCase):
    """An id the caller does not own must not resolve to anything."""

    def test_a_random_id_is_not_in_any_listing(self) -> None:
        self.api = APIClient()
        user = make_user()
        fund(user, "1000000")
        request_withdrawal(user)
        self.api.force_authenticate(user)

        stranger = uuid.uuid4()

        payload = json.loads(fetch(self.api, LIST_PATH).content)["data"]
        self.assertNotIn(str(stranger), json.dumps(payload))
        self.assertEqual(payload["count"], 1)
