"""Edge-case state machine tests for Quest & Applicant transitions:

1. Accidental Accept & 15-minute Reassign Grace Period (max 1x per quest).
2. Pending vs Post-Accept Withdrawal & Re-apply Rules.
3. Protection against Quest Cancellation after an Adventurer is accepted.
"""

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework.test import APIClient

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.quests.services import publish_quest
from apps.wallet.services.escrow import held_balance
from apps.wallet.services.ledger import account_for, balance_for
from config.errors import ErrorCode

from .helpers import QuestApiMixin, fund, make_user, publish_body


class ReassignGracePeriodTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.adv_a = make_user()
        self.adv_b = make_user()
        fund(self.giver, "200000")
        self.quest = publish_quest(
            self.giver, publish_body(payment_amount=50_000, minimum_level=1)
        )

        self.authenticate(self.adv_a)
        app_a_resp = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})
        self.app_a_id = self.body(app_a_resp)["data"]["application"]["id"]

        self.authenticate(self.adv_b)
        app_b_resp = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})
        self.app_b_id = self.body(app_b_resp)["data"]["application"]["id"]

        # Giver accidentally accepts adv_a, auto-rejecting adv_b.
        self.authenticate(self.giver)
        approve_resp = self.post(
            f"/api/v1/quests/{self.quest.id}/approve/",
            {"application_id": self.app_a_id},
        )
        self.assertEqual(approve_resp.status_code, 200)

    def test_reassign_within_grace_reopens_restores_peers_keeps_escrow_and_no_penalty(
        self,
    ) -> None:
        initial_trust = self.adv_a.trust_score
        initial_held = held_balance(self.giver)
        self.assertEqual(initial_held, Decimal("50000"))

        # Quest detail exposes the selected executor (`assigned_applicant`) to giver.
        detail_resp = self.get(f"/api/v1/quests/{self.quest.id}/")
        self.assertEqual(detail_resp.status_code, 200)
        detail_data = self.body(detail_resp)["data"]
        self.assertTrue(detail_data["can_reassign"])
        self.assertIsNotNone(detail_data["assigned_applicant"])
        self.assertEqual(
            detail_data["assigned_applicant"]["username"], self.adv_a.username
        )
        self.assertTrue(detail_data["assigned_applicant"]["is_verified"])

        resp = self.post(f"/api/v1/quests/{self.quest.id}/reassign/", {})
        self.assertEqual(resp.status_code, 200)
        data = self.body(resp)["data"]
        self.assertEqual(data["quest"]["status"], QuestStatus.APPLIED)
        self.assertEqual(data["quest"]["reassign_count"], 1)
        self.assertEqual(
            data["application"]["status"], ApplicationStatus.WITHDRAWN_BY_GIVER
        )
        self.assertEqual(data["restored_applications"], 1)

        # Auto-rejected peer is back to `applied` so the giver can pick them.
        app_b = QuestApplication.objects.get(id=self.app_b_id)
        self.assertEqual(app_b.status, ApplicationStatus.APPLIED)
        self.assertIsNone(app_b.decided_at)

        # Escrow stays held untouched; unassigned adventurer takes no penalty.
        self.assertEqual(held_balance(self.giver), Decimal("50000"))
        self.adv_a.refresh_from_db()
        self.assertEqual(self.adv_a.trust_score, initial_trust)

        # Re-accepting adv_b works, and a second reassign is refused (max 1x).
        second_approve = self.post(
            f"/api/v1/quests/{self.quest.id}/approve/",
            {"application_id": self.app_b_id},
        )
        self.assertEqual(second_approve.status_code, 200)

        second_reassign = self.post(f"/api/v1/quests/{self.quest.id}/reassign/", {})
        self.assertEqual(second_reassign.status_code, 409)
        self.assertEqual(
            self.body(second_reassign)["error"]["code"],
            ErrorCode.QUEST_REASSIGN_LIMIT_REACHED,
        )

    def test_reassign_refused_after_grace_period_expires(self) -> None:
        Quest.objects.filter(id=self.quest.id).update(
            accepted_at=timezone.now() - timedelta(minutes=16)
        )
        resp = self.post(f"/api/v1/quests/{self.quest.id}/reassign/", {})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(
            self.body(resp)["error"]["code"], ErrorCode.QUEST_REASSIGN_GRACE_EXPIRED
        )

    def test_reassign_refused_once_work_has_started(self) -> None:
        self.authenticate(self.adv_a)
        start_resp = self.post(f"/api/v1/quests/{self.quest.id}/start/", {})
        self.assertEqual(start_resp.status_code, 200)

        self.authenticate(self.giver)
        resp = self.post(f"/api/v1/quests/{self.quest.id}/reassign/", {})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(
            self.body(resp)["error"]["code"], ErrorCode.QUEST_REASSIGN_NOT_ALLOWED
        )


class WithdrawAndReapplyRuleTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.adventurer = make_user()
        fund(self.giver, "200000")
        self.quest = publish_quest(
            self.giver, publish_body(payment_amount=50_000, minimum_level=1)
        )

    def test_pending_withdraw_has_no_penalty_and_allows_one_reapply(self) -> None:
        initial_trust = self.adventurer.trust_score
        self.authenticate(self.adventurer)

        # 1st apply -> pending withdraw
        self.assertEqual(
            self.post(f"/api/v1/quests/{self.quest.id}/apply/", {}).status_code, 201
        )
        w1 = self.post(f"/api/v1/quests/{self.quest.id}/application/cancel/", {})
        self.assertEqual(w1.status_code, 200)
        self.assertEqual(
            self.body(w1)["data"]["application"]["status"],
            ApplicationStatus.WITHDRAWN_PENDING,
        )
        self.quest.refresh_from_db()
        self.assertEqual(self.quest.status, QuestStatus.OPEN)
        self.adventurer.refresh_from_db()
        self.assertEqual(self.adventurer.trust_score, initial_trust)

        # Re-apply (1x allowed) -> withdraw again
        self.assertEqual(
            self.post(f"/api/v1/quests/{self.quest.id}/apply/", {}).status_code, 201
        )
        w2 = self.post(f"/api/v1/quests/{self.quest.id}/application/cancel/", {})
        self.assertEqual(w2.status_code, 200)

        # 3rd apply blocked (max 1x re-apply reached)
        third = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})
        self.assertEqual(third.status_code, 400)
        self.assertEqual(
            self.body(third)["error"]["code"], ErrorCode.REAPPLY_LIMIT_REACHED
        )

    def test_post_accept_withdraw_reopens_penalizes_trust_and_blocks_reapply(
        self,
    ) -> None:
        # Give adventurer an initial trust score so penalty is observable.
        self.adventurer.trust_score = Decimal("100.00")
        self.adventurer.save(update_fields=["trust_score"])

        self.authenticate(self.adventurer)
        apply_resp = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})
        app_id = self.body(apply_resp)["data"]["application"]["id"]

        self.authenticate(self.giver)
        self.assertEqual(
            self.post(
                f"/api/v1/quests/{self.quest.id}/approve/",
                {"application_id": app_id},
            ).status_code,
            200,
        )

        # Adventurer withdraws after acceptance.
        self.authenticate(self.adventurer)
        w_resp = self.post(
            f"/api/v1/quests/{self.quest.id}/application/cancel/",
            {"reason": "Berhalangan mendadak"},
        )
        self.assertEqual(w_resp.status_code, 200)
        self.quest.refresh_from_db()
        self.assertEqual(self.quest.status, QuestStatus.OPEN)
        self.assertEqual(held_balance(self.giver), Decimal("50000"))

        self.adventurer.refresh_from_db()
        self.assertLess(self.adventurer.trust_score, Decimal("100.00"))

        # Re-applying to the same quest is permanently blocked.
        reapply = self.post(f"/api/v1/quests/{self.quest.id}/apply/", {})
        self.assertEqual(reapply.status_code, 400)
        self.assertEqual(
            self.body(reapply)["error"]["code"],
            ErrorCode.REAPPLY_AFTER_WITHDRAW_PROHIBITED,
        )


class QuestCancellationProtectionTests(QuestApiMixin):
    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.adventurer = make_user()
        fund(self.giver, "100000")
        self.quest = publish_quest(
            self.giver, publish_body(payment_amount=50_000, minimum_level=1)
        )

    def test_cancel_while_open_refunds_full_escrow(self) -> None:
        self.authenticate(self.giver)
        resp = self.post(f"/api/v1/quests/{self.quest.id}/cancel/", {})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(held_balance(self.giver), Decimal("0"))
        self.assertEqual(
            balance_for(account_for(self.giver)).available, Decimal("100000")
        )

    def test_cancel_blocked_once_applicant_is_accepted_or_in_progress(self) -> None:
        self.authenticate(self.adventurer)
        app_id = self.body(self.post(f"/api/v1/quests/{self.quest.id}/apply/", {}))[
            "data"
        ]["application"]["id"]

        self.authenticate(self.giver)
        self.assertEqual(
            self.post(
                f"/api/v1/quests/{self.quest.id}/approve/",
                {"application_id": app_id},
            ).status_code,
            200,
        )

        cancel_accepted = self.post(f"/api/v1/quests/{self.quest.id}/cancel/", {})
        self.assertEqual(cancel_accepted.status_code, 409)
        self.assertEqual(
            self.body(cancel_accepted)["error"]["code"],
            ErrorCode.QUEST_NOT_CANCELLABLE,
        )
        self.assertEqual(held_balance(self.giver), Decimal("50000"))

        # Move to in_progress and verify cancel is still blocked.
        self.authenticate(self.adventurer)
        self.assertEqual(
            self.post(f"/api/v1/quests/{self.quest.id}/start/", {}).status_code, 200
        )

        self.authenticate(self.giver)
        cancel_in_progress = self.post(f"/api/v1/quests/{self.quest.id}/cancel/", {})
        self.assertEqual(cancel_in_progress.status_code, 409)
        self.assertEqual(
            self.body(cancel_in_progress)["error"]["code"],
            ErrorCode.QUEST_NOT_CANCELLABLE,
        )
        self.assertEqual(held_balance(self.giver), Decimal("50000"))
