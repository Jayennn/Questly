from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import connections, transaction
from django.test import TransactionTestCase, skipUnlessDBFeature
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.notifications.models import Notification
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import QuestApplication, Tip
from apps.quests.services.tips import send_tip
from apps.wallet.models import LedgerEntry
from apps.wallet.services.escrow import hold_for_quest
from apps.wallet.services.ledger import wallet_balance

from .helpers import QuestApiMixin, fund, make_quest, make_user


class TipTests(QuestApiMixin):
    def setUp(self):
        self.giver = make_user()
        self.runner = make_user()
        fund(self.giver, "60000")
        self.quest = make_quest(self.giver, status=QuestStatus.COMPLETED)
        hold_for_quest(self.giver, self.quest)
        QuestApplication.objects.create(
            quest=self.quest, adventurer=self.runner, status=ApplicationStatus.ACCEPTED
        )
        self.url = f"/api/v1/quests/{self.quest.id}/"
        self.api = APIClient()
        self.api.force_authenticate(self.giver)
        self.api.credentials(HTTP_IDEMPOTENCY_KEY="test-key")
        self.payload = {"amount": 10000, "note": "Terima kasih!"}

    def test_receipt_survives_confirmation_and_retries(self):
        response = self.post(self.url + "tip/", self.payload)
        self.assertEqual(response.status_code, 200)
        receipt = self.body(response)["data"]
        self.assertEqual(receipt["amount"], 10000)
        self.assertEqual(receipt["note"], self.payload["note"])
        self.quest.refresh_from_db()
        self.assertEqual(self.quest.status, QuestStatus.COMPLETED)
        self.assertEqual(wallet_balance(self.runner).available, 10000)
        self.assertEqual(self.post(self.url + "confirm/", {}).status_code, 200)
        self.assertEqual(
            self.body(self.post(self.url + "tip/", self.payload))["data"], receipt
        )
        self.assertEqual(wallet_balance(self.giver).available, 0)
        self.assertEqual(wallet_balance(self.runner).available, 55000)
        audit = AuditLog.objects.get(action="tip_sent", object_id=self.quest.id)
        self.assertNotIn("note", audit.metadata)
        entries = LedgerEntry.objects.filter(
            transaction__event_type="tip", transaction__reference_id=self.quest.id
        )
        self.assertCountEqual(
            entries.values_list("direction", "amount"),
            [("debit", 10000), ("credit", 10000)],
        )
        self.assertEqual(
            Notification.objects.get(
                recipient=self.runner, type="tip_received"
            ).payload,
            {"quest_id": str(self.quest.id), **self.payload},
        )
        self.assertEqual(self.body(self.get(self.url))["data"]["tip_amount"], 10000)
        history = self.body(self.get("/api/v1/quests/?scope=mine"))["data"]["results"]
        self.assertEqual(history[0]["tip_amount"], 10000)
        self.api.force_authenticate(self.runner)
        self.assertNotIn("tip_amount", self.body(self.get(self.url))["data"])

    def test_paid_quest_and_conflicting_retries(self):
        self.quest.status = QuestStatus.PAID
        self.quest.save()
        self.assertEqual(self.post(self.url + "tip/", {"amount": 1}).status_code, 200)
        for payload in [{"amount": 2}, {"amount": 1, "note": "changed"}]:
            response = self.post(self.url + "tip/", payload)
            self.assertEqual(response.status_code, 409)
            self.assertEqual(
                self.body(response)["error"]["code"], "IDEMPOTENCY_KEY_REUSED"
            )
        self.api.credentials(HTTP_IDEMPOTENCY_KEY="second-key")
        response = self.post(self.url + "tip/", self.payload)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.body(response)["error"]["code"], "TIP_ALREADY_SENT")
        self.assertEqual(wallet_balance(self.runner).available, 1)

    def test_insufficient_balance_rolls_back_and_allows_retry(self):
        response = self.post(self.url + "tip/", {"amount": 10001})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.body(response)["error"]["code"], "INSUFFICIENT_BALANCE")
        self.assert_unpaid()
        self.assertEqual(self.post(self.url + "tip/", self.payload).status_code, 200)

    def test_only_authenticated_owner(self):
        for actor, expected in [(None, 401), (self.runner, 404), (make_user(), 404)]:
            self.api.force_authenticate(actor)
            self.assertEqual(
                self.post(self.url + "tip/", self.payload).status_code, expected
            )
        self.assert_unpaid()

    def test_before_completion(self):
        self.quest.status = QuestStatus.IN_PROGRESS
        self.quest.save()
        self.assertEqual(self.post(self.url + "tip/", self.payload).status_code, 409)
        self.assert_unpaid()

    def test_invalid_amount_note_and_missing_key(self):
        for amount in [0, -1, 1.5, 10**12]:
            self.assertEqual(
                self.post(self.url + "tip/", {"amount": amount}).status_code, 400
            )
        self.assertEqual(
            self.post(self.url + "tip/", {"amount": 1, "note": "x" * 201}).status_code,
            400,
        )
        self.api.credentials()
        self.assertEqual(self.post(self.url + "tip/", self.payload).status_code, 400)
        self.assert_unpaid()

    def test_service_rollback_removes_entire_transfer(self):
        with transaction.atomic():
            send_tip(self.giver, self.quest.id, key="roll-back", amount=500)
            transaction.set_rollback(True)
        self.assert_unpaid()

    def assert_unpaid(self):
        self.assertFalse(Tip.objects.exists())
        self.assertFalse(AuditLog.objects.filter(action="tip_sent").exists())
        self.assertFalse(Notification.objects.filter(type="tip_received").exists())
        self.assertEqual(wallet_balance(self.runner).available, 0)
        self.assertEqual(wallet_balance(self.giver).available, 10000)


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentTipTests(TransactionTestCase):
    def test_two_simultaneous_requests_receive_one_receipt(self):
        giver, runner = make_user(), make_user()
        fund(giver, "10000")
        quest = make_quest(giver, status=QuestStatus.PAID)
        QuestApplication.objects.create(
            quest=quest, adventurer=runner, status=ApplicationStatus.ACCEPTED
        )
        ready = Barrier(2, timeout=10)

        def submit():
            try:
                ready.wait()
                return send_tip(giver, quest.id, key="same-key", amount=5000).created_at
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.submit(submit), pool.submit(submit)
            self.assertEqual(first.result(), second.result())
        self.assertEqual(wallet_balance(giver).available, 5000)
        self.assertEqual(wallet_balance(runner).available, 5000)
        self.assertEqual(Notification.objects.filter(type="tip_received").count(), 1)
