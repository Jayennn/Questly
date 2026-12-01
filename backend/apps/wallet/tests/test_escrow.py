"""Escrow: hold, release, refund, and the invariants that make it trustworthy.

The tests that matter are the ones a plausible-looking implementation would fail:
an unbalanced journal, a double refund, a commission that does not add back to
the amount, and money that leaves the system.
"""

import json
from decimal import Decimal
from typing import cast

from django.http import HttpResponse
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.quests.models import Quest
from apps.quests.tests.helpers import (
    attach_evidence,
    fund,
    make_quest,
    make_user,
)
from apps.users.models import User
from apps.wallet.enums import EscrowStatus
from apps.wallet.models import EscrowHold, LedgerEntry, LedgerTransaction
from apps.wallet.services import (
    account_for,
    balance_for,
    commission_account,
    escrow_account,
    global_sum,
    held_balance,
    hold_for_quest,
    refund_escrow,
    release_escrow,
    split_commission,
)
from config.errors import ErrorCode, ServiceError
from config.testing import ThrottleIsolatedTestCase


def funded_user(amount: str = "1000000") -> User:
    user = make_user()
    fund(user, amount)
    return user


class CommissionTests(TestCase):
    def test_ten_percent_of_a_round_amount(self) -> None:
        commission, net = split_commission(Decimal("50000"))

        self.assertEqual(commission, Decimal("5000"))
        self.assertEqual(net, Decimal("45000"))

    def test_an_odd_amount_rounds_half_up_and_the_parts_still_add_up(self) -> None:
        # 10 percent of 33 333 is 3 333.3; half-up gives 3 333 and the remainder
        # stays with the Adventurer. The point of the test is that net is the
        # remainder, so no rupiah vanishes.
        commission, net = split_commission(Decimal("33333"))

        self.assertEqual(commission, Decimal("3333"))
        self.assertEqual(net, Decimal("30000"))
        self.assertEqual(commission + net, Decimal("33333"))

    def test_the_parts_always_add_back_to_the_amount(self) -> None:
        for amount in ("1", "7", "999", "10001", "123457", "5000000"):
            commission, net = split_commission(Decimal(amount))
            self.assertEqual(
                commission + net,
                Decimal(amount),
                f"{amount} did not split cleanly",
            )

    @override_settings(COMMISSION_RATE=0.25)
    def test_the_rate_comes_from_settings(self) -> None:
        commission, _ = split_commission(Decimal("1000"))

        self.assertEqual(commission, Decimal("250"))


class HoldTests(TestCase):
    def test_publishing_holds_the_payment_amount(self) -> None:
        giver = funded_user()

        quest = make_quest(giver)
        hold = hold_for_quest(giver, quest)

        self.assertEqual(hold.amount, Decimal("50000"))
        self.assertEqual(hold.status, EscrowStatus.HELD)
        self.assertEqual(balance_for(account_for(giver)).available, Decimal("950000"))
        self.assertEqual(held_balance(giver), Decimal("50000"))

    def test_a_hold_moves_money_out_of_available_into_escrow(self) -> None:
        giver = funded_user()
        quest = make_quest(giver)

        hold_for_quest(giver, quest)

        self.assertEqual(balance_for(escrow_account(quest)).available, Decimal("50000"))

    def test_holding_without_funds_is_refused(self) -> None:
        giver = make_user()
        quest = make_quest(giver)

        with self.assertRaises(ServiceError) as caught:
            hold_for_quest(giver, quest)

        self.assertEqual(caught.exception.status_code, 402)
        self.assertEqual(caught.exception.code, ErrorCode.INSUFFICIENT_BALANCE)
        self.assertFalse(EscrowHold.objects.exists())

    def test_holding_twice_posts_once(self) -> None:
        giver = funded_user()
        quest = make_quest(giver)

        hold_for_quest(giver, quest)
        hold_for_quest(giver, quest)

        self.assertEqual(EscrowHold.objects.count(), 1)
        self.assertEqual(
            LedgerTransaction.objects.filter(event_type="escrow_hold").count(), 1
        )
        self.assertEqual(balance_for(account_for(giver)).available, Decimal("950000"))


class ReleaseTests(TestCase):
    def setUp(self) -> None:
        self.giver = funded_user()
        self.adventurer = make_user()
        self.quest = make_quest(self.giver)
        hold_for_quest(self.giver, self.quest)

    def test_release_pays_the_adventurer_and_the_platform(self) -> None:
        release_escrow(self.quest, self.adventurer)

        self.assertEqual(
            balance_for(account_for(self.adventurer)).available, Decimal("45000")
        )
        self.assertEqual(balance_for(commission_account()).available, Decimal("5000"))

    def test_the_giver_is_charged_nothing_at_release(self) -> None:
        before = balance_for(account_for(self.giver)).available

        release_escrow(self.quest, self.adventurer)

        self.assertEqual(balance_for(account_for(self.giver)).available, before)

    def test_release_empties_the_escrow_account(self) -> None:
        release_escrow(self.quest, self.adventurer)

        self.assertEqual(
            balance_for(escrow_account(self.quest)).available, Decimal("0")
        )
        self.assertEqual(held_balance(self.giver), Decimal("0"))

    def test_release_marks_the_hold_released(self) -> None:
        release_escrow(self.quest, self.adventurer)

        hold = EscrowHold.objects.get(quest=self.quest)
        self.assertEqual(hold.status, EscrowStatus.RELEASED)
        self.assertIsNotNone(hold.released_at)

    def test_a_second_release_is_refused(self) -> None:
        release_escrow(self.quest, self.adventurer)

        with self.assertRaises(ServiceError) as caught:
            release_escrow(self.quest, self.adventurer)

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.ESCROW_ALREADY_SETTLED)
        self.assertEqual(
            balance_for(account_for(self.adventurer)).available, Decimal("45000")
        )


class RefundTests(TestCase):
    def setUp(self) -> None:
        self.giver = funded_user()
        self.quest = make_quest(self.giver)
        hold_for_quest(self.giver, self.quest)

    def test_a_refund_returns_the_full_amount(self) -> None:
        refund_escrow(self.quest, self.giver)

        self.assertEqual(
            balance_for(account_for(self.giver)).available, Decimal("1000000")
        )
        self.assertEqual(held_balance(self.giver), Decimal("0"))

    def test_a_refund_takes_no_commission(self) -> None:
        refund_escrow(self.quest, self.giver)

        self.assertEqual(balance_for(commission_account()).available, Decimal("0"))

    def test_refunding_twice_posts_once(self) -> None:
        refund_escrow(self.quest, self.giver)
        refund_escrow(self.quest, self.giver)

        self.assertEqual(
            LedgerTransaction.objects.filter(event_type="escrow_refund").count(), 1
        )
        self.assertEqual(
            balance_for(account_for(self.giver)).available, Decimal("1000000")
        )

    def test_a_released_hold_cannot_be_refunded(self) -> None:
        adventurer = make_user()
        release_escrow(self.quest, adventurer)

        refund_escrow(self.quest, self.giver)

        # The guard is the hold's state, not an inference from the ledger.
        self.assertEqual(
            balance_for(account_for(self.giver)).available, Decimal("950000")
        )
        self.assertEqual(
            LedgerTransaction.objects.filter(event_type="escrow_refund").count(), 0
        )


class InvariantTests(TestCase):
    def test_every_transaction_balances(self) -> None:
        giver = funded_user()
        adventurer = make_user()
        quest = make_quest(giver)
        hold_for_quest(giver, quest)
        release_escrow(quest, adventurer)

        for journal in LedgerTransaction.objects.all():
            debits = sum(
                (e.amount for e in journal.entries.all() if e.direction == "debit"),
                Decimal("0"),
            )
            credits = sum(
                (e.amount for e in journal.entries.all() if e.direction == "credit"),
                Decimal("0"),
            )
            self.assertEqual(debits, credits, f"{journal.id} is unbalanced")

    def test_the_global_sum_is_zero_after_a_full_cycle(self) -> None:
        giver = funded_user()
        adventurer = make_user()
        quest = make_quest(giver)
        hold_for_quest(giver, quest)
        release_escrow(quest, adventurer)

        # EXTERNAL_GATEWAY is a real account, so money entering and leaving the
        # platform nets to zero across every account.
        self.assertEqual(global_sum(), Decimal("0"))

    def test_the_global_sum_is_zero_after_a_refund(self) -> None:
        giver = funded_user()
        quest = make_quest(giver)
        hold_for_quest(giver, quest)
        refund_escrow(quest, giver)

        self.assertEqual(global_sum(), Decimal("0"))

    def test_an_entry_is_never_updated(self) -> None:
        giver = funded_user()
        quest = make_quest(giver)
        hold_for_quest(giver, quest)

        # Nothing in the codebase updates an entry; this pins the expectation so
        # a future "correction" is a deliberate decision, not an accident.
        before = list(LedgerEntry.objects.values_list("id", "amount", "direction"))
        refund_escrow(quest, giver)
        after = list(
            LedgerEntry.objects.filter(id__in=[row[0] for row in before]).values_list(
                "id", "amount", "direction"
            )
        )

        self.assertEqual(before, after)


class LifecycleEscrowTests(ThrottleIsolatedTestCase):
    """The postings happen through the quest endpoints, not only in the service."""

    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        fund(self.giver, "1000000")
        self.adventurer = make_user()

    def post(self, path: str, data: dict) -> HttpResponse:
        return cast(HttpResponse, self.api.post(path, data, format="json"))

    def body(self, response: HttpResponse) -> dict:
        return cast(dict, json.loads(response.content))

    def authenticate(self, user: User) -> None:
        response = self.post(
            "/api/v1/auth/login/", {"email": user.email, "password": "Password123!"}
        )
        self.api.credentials(
            HTTP_AUTHORIZATION="Bearer "
            + self.body(response)["data"]["tokens"]["access"]
        )

    def publish(self) -> str:
        from apps.quests.tests.helpers import publish_body

        self.authenticate(self.giver)
        response = self.post("/api/v1/quests/", publish_body(minimum_level=1))
        self.assertEqual(response.status_code, 201)
        return self.body(response)["data"]["id"]

    def accept(self, quest_id: str) -> None:
        self.authenticate(self.adventurer)
        applied = self.post(f"/api/v1/quests/{quest_id}/apply/", {})
        self.assertEqual(applied.status_code, 201)
        application_id = self.body(applied)["data"]["application"]["id"]

        self.authenticate(self.giver)
        approved = self.post(
            f"/api/v1/quests/{quest_id}/approve/", {"application_id": application_id}
        )
        self.assertEqual(approved.status_code, 200)

    def test_publishing_holds_escrow_through_the_endpoint(self) -> None:
        quest_id = self.publish()

        hold = EscrowHold.objects.get(quest_id=quest_id)
        self.assertEqual(hold.status, EscrowStatus.HELD)
        self.assertEqual(
            balance_for(account_for(self.giver)).available, Decimal("950000")
        )

    def test_confirming_releases_through_the_endpoint(self) -> None:
        quest_id = self.publish()
        self.accept(quest_id)

        self.authenticate(self.adventurer)
        self.assertEqual(
            self.post(f"/api/v1/quests/{quest_id}/start/", {}).status_code, 200
        )
        # Completion requires evidence (E-34).
        attach_evidence(Quest.objects.get(id=quest_id), self.adventurer)
        self.assertEqual(
            self.post(f"/api/v1/quests/{quest_id}/complete/", {}).status_code, 200
        )

        self.authenticate(self.giver)
        self.assertEqual(
            self.post(f"/api/v1/quests/{quest_id}/confirm/", {}).status_code, 200
        )

        self.assertEqual(
            balance_for(account_for(self.adventurer)).available, Decimal("45000")
        )
        self.assertEqual(
            EscrowHold.objects.get(quest_id=quest_id).status, EscrowStatus.RELEASED
        )

    def test_cancelling_refunds_through_the_endpoint(self) -> None:
        quest_id = self.publish()

        self.authenticate(self.giver)
        self.assertEqual(
            self.post(f"/api/v1/quests/{quest_id}/cancel/", {}).status_code, 200
        )

        self.assertEqual(
            balance_for(account_for(self.giver)).available, Decimal("1000000")
        )
        self.assertEqual(
            EscrowHold.objects.get(quest_id=quest_id).status, EscrowStatus.REFUNDED
        )

    def test_expiry_refunds_through_the_sweep(self) -> None:
        from datetime import timedelta

        from django.utils import timezone

        from apps.quests.services import expire_quests

        quest_id = self.publish()
        now = timezone.now()
        Quest.objects.filter(id=quest_id).update(
            start_by=now - timedelta(hours=2), expires_at=now - timedelta(hours=1)
        )

        expire_quests()

        self.assertEqual(
            balance_for(account_for(self.giver)).available, Decimal("1000000")
        )
        self.assertEqual(
            EscrowHold.objects.get(quest_id=quest_id).status, EscrowStatus.REFUNDED
        )

    def test_the_wallet_reports_held_funds(self) -> None:
        self.publish()

        self.authenticate(self.giver)
        response = cast(HttpResponse, self.api.get("/api/v1/wallet/"))
        data = self.body(response)["data"]

        self.assertEqual(data["available_balance"], "950000.00")
        self.assertEqual(data["held_balance"], "50000.00")
        self.assertEqual(data["total_balance"], "1000000.00")
