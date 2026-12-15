"""Integration tests for production edge-case protections EC-15 through EC-23."""

from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.moderation.models import Report, ReportTargetType
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.quests.services import (
    apply_to_quest,
    approve_application,
    publish_quest,
    request_revision,
)
from apps.users.enums import (
    AccountStatus,
    Role,
    VerificationDecision,
    VerificationStatus,
)
from apps.users.models import VerificationSubmission
from apps.users.services.sanctions import suspend
from apps.users.services.verification import _ensure_nik_unique
from apps.wallet.enums import WithdrawalStatus
from apps.wallet.models import BankAccount, Withdrawal
from apps.wallet.services import bank_accounts, withdrawals
from apps.wallet.services.ledger import account_for, balance_for
from config.errors import ErrorCode, ServiceError

from .helpers import QuestApiMixin, fund, make_quest, make_user, publish_body


class ActiveQuestQuotaTests(QuestApiMixin):
    """EC-16: Adventurer capped at 3 concurrent active quests."""

    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.adventurer = make_user()
        fund(self.giver, "500000")

    def test_fourth_concurrent_application_is_rejected(self) -> None:
        for _ in range(3):
            q = publish_quest(
                self.giver, publish_body(payment_amount=50_000, minimum_level=1)
            )
            app = apply_to_quest(self.adventurer, q.id).application
            approve_application(self.giver, q.id, app.id)

        fourth = publish_quest(
            self.giver, publish_body(payment_amount=50_000, minimum_level=1)
        )
        self.authenticate(self.adventurer)
        resp = self.post(f"/api/v1/quests/{fourth.id}/apply/", {})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(
            self.body(resp)["error"]["code"], ErrorCode.ACTIVE_QUEST_LIMIT_REACHED
        )


class RevisionCapAndAutoReleaseTests(QuestApiMixin):
    """EC-17 & EC-18: Max 2 evidence revisions & idempotent auto_release_escrows."""

    def setUp(self) -> None:
        self.api = APIClient()
        self.giver = make_user()
        self.adventurer = make_user()
        fund(self.giver, "200000")
        self.quest = publish_quest(
            self.giver, publish_body(payment_amount=50_000, minimum_level=1)
        )
        app = apply_to_quest(self.adventurer, self.quest.id).application
        approve_application(self.giver, self.quest.id, app.id)

    def test_revision_capped_at_two_and_auto_release_is_idempotent(self) -> None:
        # Simulate completed quest twice -> 2 revisions allowed, 3rd refused.
        for expected_count in (1, 2):
            Quest.objects.filter(id=self.quest.id).update(
                status=QuestStatus.COMPLETED,
                completed_at=timezone.now(),
                confirmation_deadline_at=timezone.now() + timedelta(hours=48),
            )
            result = request_revision(
                self.giver, self.quest.id, f"Tolong perbaiki foto ke-{expected_count}"
            )
            self.assertEqual(result.quest.status, QuestStatus.IN_PROGRESS)
            self.assertEqual(result.quest.revision_count, expected_count)
            self.assertIsNone(result.quest.confirmation_deadline_at)

        Quest.objects.filter(id=self.quest.id).update(
            status=QuestStatus.COMPLETED,
            completed_at=timezone.now() - timedelta(hours=49),
            confirmation_deadline_at=timezone.now() - timedelta(hours=1),
        )
        with self.assertRaises(ServiceError) as caught:
            request_revision(self.giver, self.quest.id, "Revisi ketiga")
        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.REVISION_LIMIT_REACHED)

        # EC-18: auto_release_escrows releases escrow once and is idempotent on re-run.
        with override_settings(AUTO_RELEASE_ENABLED=True):
            out1 = StringIO()
            call_command("auto_release_escrows", stdout=out1)
            self.assertIn("Released 1 quest(s).", out1.getvalue())

            self.quest.refresh_from_db()
            self.assertEqual(self.quest.status, QuestStatus.PAID)
            bal_after_first = balance_for(account_for(self.adventurer)).available
            self.assertGreater(bal_after_first, Decimal("0"))

            out2 = StringIO()
            call_command("auto_release_escrows", stdout=out2)
            self.assertIn("Nothing to release.", out2.getvalue())
            self.assertEqual(
                balance_for(account_for(self.adventurer)).available, bal_after_first
            )


class WalletBankAndWithdrawalGuardsTests(QuestApiMixin):
    """EC-19, EC-20 & EC-21b: Withdrawal refund, bank delete guard, bank uniqueness."""

    def setUp(self) -> None:
        self.user_a = make_user()
        self.user_b = make_user()
        VerificationSubmission.objects.create(
            user=self.user_a,
            legal_name="Budi Santoso",
            id_number="6471051405970011",
            status=VerificationDecision.APPROVED,
        )
        VerificationSubmission.objects.create(
            user=self.user_b,
            legal_name="Budi Santoso",
            id_number="6471051405970022",
            status=VerificationDecision.APPROVED,
        )

    def test_bank_account_uniqueness_and_pending_withdrawal_delete_guard(self) -> None:
        acct_a = bank_accounts.add(
            self.user_a,
            {
                "bank_code": "BCA",
                "account_number": "1234567890",
                "account_holder_name": "Budi Santoso",
            },
        )

        # EC-21b: Another user cannot register the same bank account number.
        with self.assertRaises(ServiceError) as dup:
            bank_accounts.add(
                self.user_b,
                {
                    "bank_code": "BCA",
                    "account_number": "1234567890",
                    "account_holder_name": "Budi Santoso",
                },
            )
        self.assertEqual(dup.exception.status_code, 400)
        self.assertEqual(dup.exception.code, ErrorCode.BANK_ACCOUNT_IN_USE)

        # EC-20: Deleting bank account with pending/processing withdrawal is blocked.
        w = Withdrawal.objects.create(
            user=self.user_a,
            bank_account=acct_a,
            external_id="wd-test-ec20",
            amount=Decimal("50000"),
            total_debited=Decimal("50000"),
            bank_code=acct_a.bank_code,
            account_number=acct_a.account_number,
            account_holder_name=acct_a.account_holder_name,
            status=WithdrawalStatus.PROCESSING,
        )
        with self.assertRaises(ServiceError) as blocked:
            bank_accounts.delete(self.user_a, acct_a.id)
        self.assertEqual(blocked.exception.status_code, 400)
        self.assertEqual(
            blocked.exception.code, ErrorCode.BANK_ACCOUNT_HAS_PENDING_WITHDRAWAL
        )
        self.assertTrue(BankAccount.objects.filter(pk=acct_a.pk).exists())

        # Once withdrawal settles/fails, deletion succeeds.
        w.status = WithdrawalStatus.FAILED
        w.save(update_fields=["status"])
        bank_accounts.delete(self.user_a, acct_a.id)
        self.assertFalse(BankAccount.objects.filter(pk=acct_a.pk).exists())

    def test_failed_withdrawal_refunds_full_balance_atomically(self) -> None:
        # EC-19: Failing a withdrawal returns 100% of amount to available balance.
        fund(self.user_a, "100000")
        acct = bank_accounts.add(
            self.user_a,
            {
                "bank_code": "BRI",
                "account_number": "9988776655",
                "account_holder_name": "Budi Santoso",
            },
        )
        created, _ = withdrawals.request_withdrawal(
            self.user_a, {"bank_account_id": str(acct.id), "amount": 50_000}
        )
        self.assertLess(
            balance_for(account_for(self.user_a)).available, Decimal("100000")
        )

        withdrawals.fail(created.id, code="BANK_REJECTED")
        self.assertEqual(
            balance_for(account_for(self.user_a)).available, Decimal("100000")
        )


class AntiFraudAndSuspendActiveQuestTests(QuestApiMixin):
    """EC-21a, EC-22 & EC-23: NIK uniqueness, wash-trading cap, active suspend."""

    def test_nik_uniqueness_blocks_verified_and_banned_reuse(self) -> None:
        u1 = make_user()
        u2 = make_user(verified=False)
        VerificationSubmission.objects.create(
            user=u1,
            legal_name="Rina Putri",
            id_number="6471056203980099",
            status=VerificationDecision.APPROVED,
        )
        with self.assertRaises(ServiceError) as caught:
            _ensure_nik_unique(u2, "6471056203980099")
        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.IDENTITY_NUMBER_ALREADY_USED)

        # Also blocked if u1 was banned (ban evasion).
        u1.account_status = AccountStatus.BANNED
        u1.verification_status = VerificationStatus.UNVERIFIED
        u1.save(update_fields=["account_status", "verification_status"])
        with self.assertRaises(ServiceError) as banned_caught:
            _ensure_nik_unique(u2, "6471056203980099")
        self.assertEqual(
            banned_caught.exception.code, ErrorCode.IDENTITY_NUMBER_ALREADY_USED
        )

    def test_wash_trading_caps_trust_completed_count_at_two_per_pair(self) -> None:
        from apps.gamification.services.trust import inputs_for

        giver = make_user()
        adventurer = make_user()
        for _ in range(5):
            q = make_quest(giver, status=QuestStatus.PAID)
            QuestApplication.objects.create(
                quest=q, adventurer=adventurer, status=ApplicationStatus.ACCEPTED
            )

        inputs = inputs_for(adventurer)
        self.assertEqual(inputs.completed_paid, 2)

    def test_suspending_participant_flags_active_quest_for_admin_review(self) -> None:
        admin = make_user()
        admin.role = Role.ADMIN
        admin.save(update_fields=["role"])
        giver = make_user()
        adventurer = make_user()
        quest = make_quest(giver, status=QuestStatus.IN_PROGRESS)
        QuestApplication.objects.create(
            quest=quest, adventurer=adventurer, status=ApplicationStatus.ACCEPTED
        )

        suspend(admin, adventurer.id, {"reason": "Pelanggaran aturan moderasi"})

        self.assertTrue(
            Report.objects.filter(
                target_type=ReportTargetType.QUEST, target_id=quest.id
            ).exists()
        )

    def test_release_suspended_assignee_by_giver_and_admin_with_evidence_guard(
        self,
    ) -> None:
        from apps.moderation.models import ReportStatus
        from apps.quests.models import QuestEvidence
        from apps.wallet.services.escrow import held_balance

        self.api = APIClient()
        admin = make_user()
        admin.role = Role.ADMIN
        admin.save(update_fields=["role"])
        giver = make_user()
        adv = make_user()
        fund(giver, "200000")

        # 1. Quest Giver releases suspended assignee when no evidence exists.
        q1 = publish_quest(giver, publish_body(payment_amount=50_000, minimum_level=1))
        app1 = apply_to_quest(adv, q1.id).application
        approve_application(giver, q1.id, app1.id)
        suspend(admin, adv.id, {"reason": "Pelanggaran moderasi sementara"})

        self.authenticate(giver)
        detail = self.body(self.get(f"/api/v1/quests/{q1.id}/"))["data"]
        self.assertTrue(detail["is_participant_suspended"])
        self.assertTrue(detail["can_release_suspended_assignee"])

        rel = self.post(f"/api/v1/quests/{q1.id}/release-suspended-assignee/", {})
        self.assertEqual(rel.status_code, 200)
        q1.refresh_from_db()
        app1.refresh_from_db()
        self.assertEqual(q1.status, QuestStatus.OPEN)
        self.assertEqual(app1.status, ApplicationStatus.CANCELLED_BY_ADMIN)
        self.assertEqual(held_balance(giver), Decimal("50000"))
        self.assertTrue(
            Report.objects.filter(
                target_type=ReportTargetType.QUEST,
                target_id=q1.id,
                status=ReportStatus.RESOLVED,
            ).exists()
        )

        # 2. If evidence already exists, Quest Giver is refused (400), Admin succeeds.
        adv2 = make_user()
        q2 = publish_quest(giver, publish_body(payment_amount=50_000, minimum_level=1))
        app2 = apply_to_quest(adv2, q2.id).application
        approve_application(giver, q2.id, app2.id)
        Quest.objects.filter(id=q2.id).update(status=QuestStatus.IN_PROGRESS)
        QuestEvidence.objects.create(
            quest=q2,
            uploaded_by=adv2,
            object_key="evidence/test/photo.jpg",
            content_type="image/jpeg",
            byte_size=1024,
            width=800,
            height=600,
        )
        suspend(admin, adv2.id, {"reason": "Pelanggaran moderasi dengan bukti"})

        self.authenticate(giver)
        detail2 = self.body(self.get(f"/api/v1/quests/{q2.id}/"))["data"]
        self.assertTrue(detail2["is_participant_suspended"])
        self.assertFalse(detail2["can_release_suspended_assignee"])

        blocked = self.post(f"/api/v1/quests/{q2.id}/release-suspended-assignee/", {})
        self.assertEqual(blocked.status_code, 400)
        self.assertEqual(
            self.body(blocked)["error"]["code"], ErrorCode.EVIDENCE_ALREADY_SUBMITTED
        )

        self.authenticate(admin)
        admin_rel = self.post(
            f"/api/v1/admin/quests/{q2.id}/release-suspended-assignee/", {}
        )
        self.assertEqual(admin_rel.status_code, 200)
        q2.refresh_from_db()
        self.assertEqual(q2.status, QuestStatus.OPEN)

    def test_suspended_applicant_visibility_is_role_based(self) -> None:
        self.api = APIClient()
        admin = make_user()
        admin.role = Role.ADMIN
        admin.save(update_fields=["role"])
        giver = make_user()
        active_adv = make_user()
        suspended_adv = make_user()
        fund(giver, "200000")

        q = publish_quest(giver, publish_body(payment_amount=50_000, minimum_level=1))
        apply_to_quest(suspended_adv, q.id, "Melamar duluan")
        apply_to_quest(active_adv, q.id, "Pelamar aktif")
        suspend(admin, suspended_adv.id, {"reason": "Pelanggaran sementara"})

        # Quest Giver sees both applicants (active first, suspended with
        # is_suspended=True) while application_count counts only active ones (1).
        self.authenticate(giver)
        giver_detail = self.body(self.get(f"/api/v1/quests/{q.id}/"))["data"]
        self.assertEqual(giver_detail["application_count"], 1)
        self.assertEqual(len(giver_detail["applicants"]), 2)
        self.assertEqual(
            giver_detail["applicants"][0]["adventurer"]["id"], str(active_adv.id)
        )
        self.assertFalse(giver_detail["applicants"][0]["is_suspended"])
        self.assertEqual(
            giver_detail["applicants"][1]["adventurer"]["id"], str(suspended_adv.id)
        )
        self.assertTrue(giver_detail["applicants"][1]["is_suspended"])

        # Approving the suspended applicant is refused.
        suspended_app_id = giver_detail["applicants"][1]["id"]
        approve_resp = self.post(
            f"/api/v1/quests/{q.id}/approve/",
            {"application_id": suspended_app_id},
        )
        self.assertEqual(approve_resp.status_code, 409)
        self.assertEqual(
            self.body(approve_resp)["error"]["code"],
            ErrorCode.APPLICANT_ACCOUNT_INACTIVE,
        )

        # Other Adventurer (active applicant) never sees suspended applicants.
        self.authenticate(active_adv)
        adv_detail = self.body(self.get(f"/api/v1/quests/{q.id}/"))["data"]
        self.assertIsNone(adv_detail["application_count"])
        self.assertEqual(adv_detail["applicants"], [])
