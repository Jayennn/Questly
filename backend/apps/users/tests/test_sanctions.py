"""Suspending, banning, and lifting a sanction.

The gap this closes: `account_status` was enforced at authentication and at
apply, and **no HTTP path could set it** — so a banned account was a state the
product could check for and never reach.

The ban side effects are the expensive half, and they are tested for the same
reason they exist: a banned Quest Giver's escrow must come back, and a banned
Adventurer's assignment must not leave a quest frozen behind an account that can
never act again.
"""

import json
import uuid
from datetime import timedelta
from io import StringIO
from typing import cast

from django.core.management import call_command
from django.http import HttpResponse
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import AuditAction, AuditLog
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import QuestApplication
from apps.quests.tests.helpers import fund, make_quest, make_user
from apps.users.enums import AccountStatus, Role, VerificationStatus
from apps.users.models import User
from apps.users.services import ban, expire_suspensions, lift, suspend
from apps.wallet.enums import EscrowStatus
from apps.wallet.models import EscrowHold
from apps.wallet.services import hold_for_quest
from apps.wallet.services.ledger import account_for, balance_for
from config.errors import ErrorCode, ServiceError

REASON = "Repeated harassment reported by three users."


def make_admin() -> User:
    admin = make_user()
    admin.role = Role.ADMIN
    admin.save(update_fields=["role"])
    return admin


class SuspendTests(TestCase):
    def setUp(self) -> None:
        self.admin = make_admin()
        self.user = make_user()

    def test_a_suspension_sets_the_status_and_keeps_verification(self) -> None:
        result = suspend(self.admin, self.user.id, {"reason": REASON})

        self.user.refresh_from_db()
        self.assertEqual(self.user.account_status, AccountStatus.SUSPENDED)
        self.assertEqual(self.user.verification_status, VerificationStatus.VERIFIED)
        self.assertEqual(result.previous_status, AccountStatus.ACTIVE)
        self.assertIsNotNone(self.user.sanctioned_at)

    def test_the_imposing_admin_is_recorded(self) -> None:
        suspend(self.admin, self.user.id, {"reason": REASON})

        self.user.refresh_from_db()
        self.assertEqual(self.user.sanctioned_by, self.admin)

    def test_an_expiry_is_stored_when_supplied(self) -> None:
        expires = timezone.now() + timedelta(days=3)

        suspend(
            self.admin,
            self.user.id,
            {"reason": REASON, "sanction_expires_at": expires.isoformat()},
        )

        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.sanction_expires_at)

    def test_an_expiry_in_the_past_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            suspend(
                self.admin,
                self.user.id,
                {
                    "reason": REASON,
                    "sanction_expires_at": (
                        timezone.now() - timedelta(hours=1)
                    ).isoformat(),
                },
            )

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.SANCTION_INVALID)

    def test_a_short_reason_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            suspend(self.admin, self.user.id, {"reason": "bad"})

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.SANCTION_INVALID)

    def test_a_ban_cannot_be_downgraded_to_a_suspension(self) -> None:
        ban(self.admin, self.user.id, {"reason": REASON})

        with self.assertRaises(ServiceError) as caught:
            suspend(self.admin, self.user.id, {"reason": REASON})

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.ACCOUNT_ALREADY_BANNED)

    def test_suspending_twice_is_idempotent(self) -> None:
        suspend(self.admin, self.user.id, {"reason": REASON})

        result = suspend(self.admin, self.user.id, {"reason": REASON})

        self.user.refresh_from_db()
        self.assertEqual(self.user.account_status, AccountStatus.SUSPENDED)
        # The earlier timestamp survives, so the second call does not pretend the
        # sanction started now.
        self.assertEqual(result.previous_status, AccountStatus.SUSPENDED)

    def test_open_quests_are_left_alone(self) -> None:
        # A suspension is reversible; cancelling would refund escrow and erase
        # standing for a decision an Admin may reverse tomorrow.
        fund(self.user)
        quest = make_quest(self.user)
        hold_for_quest(self.user, quest)

        suspend(self.admin, self.user.id, {"reason": REASON})

        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.OPEN)
        self.assertEqual(EscrowHold.objects.get(quest=quest).status, EscrowStatus.HELD)

    def test_the_action_is_audited(self) -> None:
        suspend(self.admin, self.user.id, {"reason": REASON})

        entry = AuditLog.objects.get(action=AuditAction.USER_SUSPENDED)
        self.assertEqual(entry.actor, self.admin)
        self.assertEqual(entry.object_id, self.user.id)
        self.assertEqual(entry.metadata["reason"], REASON)

    def test_an_admin_cannot_suspend_themselves(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            suspend(self.admin, self.admin.id, {"reason": REASON})

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.SELF_SANCTION_PROHIBITED)

    def test_an_admin_cannot_suspend_another_admin(self) -> None:
        other_admin = make_admin()
        with self.assertRaises(ServiceError) as caught:
            suspend(self.admin, other_admin.id, {"reason": REASON})

        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(caught.exception.code, ErrorCode.ADMIN_SANCTION_PROHIBITED)
        other_admin.refresh_from_db()
        self.assertEqual(other_admin.account_status, AccountStatus.ACTIVE)


class BanTests(TestCase):
    def setUp(self) -> None:
        self.admin = make_admin()
        self.user = make_user()

    def test_a_ban_sets_the_status_and_clears_any_expiry(self) -> None:
        ban(self.admin, self.user.id, {"reason": REASON})

        self.user.refresh_from_db()
        self.assertEqual(self.user.account_status, AccountStatus.BANNED)
        # A ban never expires on its own; a stale expiry would let the sweep
        # restore it.
        self.assertIsNone(self.user.sanction_expires_at)

    def test_a_ban_keeps_the_verification_record(self) -> None:
        ban(self.admin, self.user.id, {"reason": REASON})

        self.user.refresh_from_db()
        self.assertEqual(self.user.verification_status, VerificationStatus.VERIFIED)

    def test_banning_twice_is_refused(self) -> None:
        ban(self.admin, self.user.id, {"reason": REASON})

        with self.assertRaises(ServiceError) as caught:
            ban(self.admin, self.user.id, {"reason": REASON})

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.ACCOUNT_ALREADY_BANNED)

    def test_an_admin_cannot_ban_themselves(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            ban(self.admin, self.admin.id, {"reason": REASON})

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.SELF_SANCTION_PROHIBITED)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.account_status, AccountStatus.ACTIVE)

    def test_an_admin_cannot_ban_another_admin(self) -> None:
        other_admin = make_admin()
        with self.assertRaises(ServiceError) as caught:
            ban(self.admin, other_admin.id, {"reason": REASON})

        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(caught.exception.code, ErrorCode.ADMIN_SANCTION_PROHIBITED)
        other_admin.refresh_from_db()
        self.assertEqual(other_admin.account_status, AccountStatus.ACTIVE)

    def test_a_pending_review_account_can_be_banned(self) -> None:
        # The state a fraudulent applicant is most likely to be found in, and the
        # one version 1.0 wrongly excluded.
        self.user.verification_status = VerificationStatus.PENDING_REVIEW
        self.user.save(update_fields=["verification_status"])

        ban(self.admin, self.user.id, {"reason": REASON})

        self.user.refresh_from_db()
        self.assertEqual(self.user.account_status, AccountStatus.BANNED)

    def test_the_users_open_quests_are_cancelled_and_refunded(self) -> None:
        fund(self.user)
        quest = make_quest(self.user)
        hold_for_quest(self.user, quest)
        before = balance_for(account_for(self.user)).available

        result = ban(self.admin, self.user.id, {"reason": REASON})

        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.CANCELLED)
        self.assertEqual(
            EscrowHold.objects.get(quest=quest).status, EscrowStatus.REFUNDED
        )
        self.assertEqual(balance_for(account_for(self.user)).available, before + 50_000)
        self.assertEqual(result.cancelled_quests, 1)

    def test_pending_applications_on_the_cancelled_quest_are_closed(self) -> None:
        fund(self.user)
        quest = make_quest(self.user)
        hold_for_quest(self.user, quest)
        applicant = make_user()
        application = QuestApplication.objects.create(quest=quest, adventurer=applicant)
        quest.status = QuestStatus.APPLIED
        quest.save(update_fields=["status"])

        ban(self.admin, self.user.id, {"reason": REASON})

        application.refresh_from_db()
        self.assertEqual(application.status, ApplicationStatus.CANCELLED_BY_ADMIN)

    def test_a_held_assignment_is_released_and_the_quest_reopens(self) -> None:
        giver = make_user()
        fund(giver)
        quest = make_quest(giver, status=QuestStatus.ACCEPTED)
        hold_for_quest(giver, quest)
        application = QuestApplication.objects.create(
            quest=quest,
            adventurer=self.user,
            status=ApplicationStatus.ACCEPTED,
            decided_at=timezone.now(),
        )

        result = ban(self.admin, self.user.id, {"reason": REASON})

        quest.refresh_from_db()
        application.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.OPEN)
        self.assertEqual(application.status, ApplicationStatus.CANCELLED_BY_ADMIN)
        self.assertEqual(EscrowHold.objects.get(quest=quest).status, EscrowStatus.HELD)
        self.assertEqual(result.released_assignments, 1)

    def test_a_release_does_not_reduce_the_trust_score(self) -> None:
        # `cancelled_by_admin` is not `withdrawn` or `timed_out`: the Adventurer
        # did not choose to leave, so the completion rate must not punish them.
        from apps.gamification.services import inputs_for

        giver = make_user()
        fund(giver)
        quest = make_quest(giver, status=QuestStatus.ACCEPTED)
        hold_for_quest(giver, quest)
        QuestApplication.objects.create(
            quest=quest,
            adventurer=self.user,
            status=ApplicationStatus.ACCEPTED,
            decided_at=timezone.now(),
        )

        ban(self.admin, self.user.id, {"reason": REASON})

        self.assertEqual(inputs_for(self.user).cancelled_after_approval, 0)

    def test_pending_applications_elsewhere_are_closed(self) -> None:
        giver = make_user()
        quest = make_quest(giver)
        application = QuestApplication.objects.create(quest=quest, adventurer=self.user)

        result = ban(self.admin, self.user.id, {"reason": REASON})

        application.refresh_from_db()
        quest.refresh_from_db()
        self.assertEqual(application.status, ApplicationStatus.CANCELLED_BY_ADMIN)
        # The owning quest is otherwise untouched: its Quest Giver keeps it.
        self.assertEqual(quest.status, QuestStatus.OPEN)
        self.assertEqual(result.closed_applications, 1)

    def test_the_balance_is_not_confiscated(self) -> None:
        fund(self.user, "75000")

        ban(self.admin, self.user.id, {"reason": REASON})

        self.assertEqual(balance_for(account_for(self.user)).available, 75_000)

    def test_the_action_is_audited_with_what_it_resolved(self) -> None:
        fund(self.user)
        quest = make_quest(self.user)
        hold_for_quest(self.user, quest)

        ban(self.admin, self.user.id, {"reason": REASON})

        entry = AuditLog.objects.get(action=AuditAction.USER_BANNED)
        self.assertEqual(entry.metadata["cancelled_quests"], 1)
        self.assertEqual(entry.metadata["previous_status"], AccountStatus.ACTIVE)


class LiftTests(TestCase):
    def setUp(self) -> None:
        self.admin = make_admin()
        self.user = make_user()

    def lift(self, body=None):
        payload = {
            "reason": "The appeal was accepted after review.",
            "sanction_reason_code": "appeal_accepted",
            "confirm_verified": True,
        }
        payload.update(body or {})
        return lift(self.admin, self.user.id, payload)

    def test_a_suspension_can_be_lifted(self) -> None:
        suspend(self.admin, self.user.id, {"reason": REASON})

        result = self.lift()

        self.user.refresh_from_db()
        self.assertEqual(self.user.account_status, AccountStatus.ACTIVE)
        self.assertIsNone(self.user.sanction_expires_at)
        self.assertIsNone(self.user.sanctioned_by)
        self.assertEqual(result.previous_status, AccountStatus.SUSPENDED)

    def test_a_ban_can_be_lifted(self) -> None:
        ban(self.admin, self.user.id, {"reason": REASON})

        self.lift()

        self.user.refresh_from_db()
        self.assertEqual(self.user.account_status, AccountStatus.ACTIVE)

    def test_a_lift_does_not_verify_the_account(self) -> None:
        self.user.verification_status = VerificationStatus.UNVERIFIED
        self.user.save(update_fields=["verification_status"])
        suspend(self.admin, self.user.id, {"reason": REASON})

        self.lift()

        self.user.refresh_from_db()
        self.assertEqual(self.user.verification_status, VerificationStatus.UNVERIFIED)

    def test_the_acknowledgement_is_required(self) -> None:
        suspend(self.admin, self.user.id, {"reason": REASON})

        with self.assertRaises(ServiceError) as caught:
            self.lift({"confirm_verified": False})

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.SANCTION_INVALID)

    def test_an_unknown_reason_code_is_refused(self) -> None:
        suspend(self.admin, self.user.id, {"reason": REASON})

        with self.assertRaises(ServiceError) as caught:
            self.lift({"sanction_reason_code": "because_i_said_so"})

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.SANCTION_INVALID)

    def test_a_completed_period_cannot_describe_a_ban(self) -> None:
        ban(self.admin, self.user.id, {"reason": REASON})

        with self.assertRaises(ServiceError) as caught:
            self.lift({"sanction_reason_code": "sanction_period_completed"})

        # 422: the request is well-formed, the code cannot describe this sanction.
        self.assertEqual(caught.exception.status_code, 422)
        self.assertEqual(
            caught.exception.code, ErrorCode.SANCTION_PERIOD_COMPLETED_INVALID
        )

    def test_lifting_an_active_account_is_a_conflict(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            self.lift()

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.ACCOUNT_NOT_SANCTIONED)

    def test_the_action_is_audited_with_both_states(self) -> None:
        ban(self.admin, self.user.id, {"reason": REASON})

        self.lift()

        entry = AuditLog.objects.get(action=AuditAction.SANCTION_LIFTED)
        self.assertEqual(entry.metadata["previous_status"], AccountStatus.BANNED)
        self.assertEqual(entry.metadata["reason_code"], "appeal_accepted")


class ExpireSuspensionsTests(TestCase):
    def setUp(self) -> None:
        self.admin = make_admin()
        self.user = make_user()

    def suspend_until(self, expires_at):
        suspend(
            self.admin,
            self.user.id,
            {"reason": REASON, "sanction_expires_at": expires_at.isoformat()},
        )

    def test_an_expired_suspension_is_restored(self) -> None:
        self.suspend_until(timezone.now() + timedelta(hours=1))

        restored = expire_suspensions(now=timezone.now() + timedelta(hours=2))

        self.assertEqual([u.id for u in restored], [self.user.id])
        self.user.refresh_from_db()
        self.assertEqual(self.user.account_status, AccountStatus.ACTIVE)

    def test_a_live_suspension_is_untouched(self) -> None:
        self.suspend_until(timezone.now() + timedelta(days=1))

        self.assertEqual(expire_suspensions(), [])

        self.user.refresh_from_db()
        self.assertEqual(self.user.account_status, AccountStatus.SUSPENDED)

    def test_a_suspension_without_an_expiry_is_untouched(self) -> None:
        suspend(self.admin, self.user.id, {"reason": REASON})

        self.assertEqual(
            expire_suspensions(now=timezone.now() + timedelta(days=99)), []
        )

    def test_a_ban_is_never_restored(self) -> None:
        ban(self.admin, self.user.id, {"reason": REASON})

        self.assertEqual(
            expire_suspensions(now=timezone.now() + timedelta(days=99)), []
        )

        self.user.refresh_from_db()
        self.assertEqual(self.user.account_status, AccountStatus.BANNED)

    def test_the_restore_is_audited_without_a_human_actor(self) -> None:
        self.suspend_until(timezone.now() + timedelta(hours=1))

        expire_suspensions(now=timezone.now() + timedelta(hours=2))

        entry = AuditLog.objects.filter(action=AuditAction.SANCTION_LIFTED).first()
        self.assertIsNotNone(entry)
        assert entry is not None
        self.assertIsNone(entry.actor)
        self.assertEqual(entry.actor_label, "system")
        self.assertEqual(entry.metadata["reason_code"], "sanction_period_completed")

    def test_the_command_reports_what_it_restored(self) -> None:
        self.suspend_until(timezone.now() + timedelta(hours=1))
        out = StringIO()

        # The command reads the clock itself, so it is exercised with a
        # suspension that has already lapsed rather than a faked `now`.
        self.user.sanction_expires_at = timezone.now() - timedelta(minutes=1)
        self.user.save(update_fields=["sanction_expires_at"])
        call_command("expire_sanctions", stdout=out)

        self.assertIn("Restored 1 account", out.getvalue())

    def test_the_command_dry_run_changes_nothing(self) -> None:
        self.suspend_until(timezone.now() + timedelta(hours=1))
        self.user.sanction_expires_at = timezone.now() - timedelta(minutes=1)
        self.user.save(update_fields=["sanction_expires_at"])
        out = StringIO()

        call_command("expire_sanctions", "--dry-run", stdout=out)

        self.assertIn("Would restore 1 account", out.getvalue())
        self.user.refresh_from_db()
        self.assertEqual(self.user.account_status, AccountStatus.SUSPENDED)


class SanctionEnforcementTests(TestCase):
    """The status is only worth setting if something reads it."""

    def setUp(self) -> None:
        self.admin = make_admin()
        self.user = make_user()

    def test_a_suspended_account_cannot_authenticate(self) -> None:
        suspend(self.admin, self.user.id, {"reason": REASON})

        response = self.login()

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.ACCOUNT_SUSPENDED,
        )

    def test_a_banned_account_cannot_authenticate(self) -> None:
        ban(self.admin, self.user.id, {"reason": REASON})

        response = self.login()

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            json.loads(response.content)["error"]["code"],
            ErrorCode.ACCOUNT_BANNED,
        )

    def test_a_banned_accounts_existing_token_stops_working(self) -> None:
        # Authentication refuses a non-active account on every request, so no
        # token bookkeeping is needed for the ban to take effect.
        api = APIClient()
        token = json.loads(self.login().content)["data"]["tokens"]["access"]
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(
            cast(HttpResponse, api.get("/api/v1/users/me/")).status_code, 200
        )

        ban(self.admin, self.user.id, {"reason": REASON})

        self.assertEqual(
            cast(HttpResponse, api.get("/api/v1/users/me/")).status_code, 401
        )

    def login(self) -> HttpResponse:
        return cast(
            HttpResponse,
            APIClient().post(
                "/api/v1/auth/login/",
                {"email": self.user.email, "password": "Password123!"},
                format="json",
            ),
        )

    def test_an_unknown_user_is_not_found(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            suspend(self.admin, uuid.uuid4(), {"reason": REASON})

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.USER_NOT_FOUND)


class AdminProtectionEndpointTests(TestCase):
    """HTTP-level checks for admin sanction protection and staff flags."""

    def setUp(self) -> None:
        self.admin = make_admin()
        self.other_admin = make_admin()
        self.user = make_user()
        self.api = APIClient()
        self.api.force_authenticate(self.admin)

    def test_ban_endpoint_refuses_self_and_other_admin(self) -> None:
        self_resp = cast(
            HttpResponse,
            self.api.post(
                f"/api/v1/admin/users/{self.admin.id}/ban/",
                {"reason": REASON},
                format="json",
            ),
        )
        self.assertEqual(self_resp.status_code, 409)
        self.assertEqual(
            json.loads(self_resp.content)["error"]["code"],
            ErrorCode.SELF_SANCTION_PROHIBITED,
        )

        peer_resp = cast(
            HttpResponse,
            self.api.post(
                f"/api/v1/admin/users/{self.other_admin.id}/ban/",
                {"reason": REASON},
                format="json",
            ),
        )
        self.assertEqual(peer_resp.status_code, 403)
        self.assertEqual(
            json.loads(peer_resp.content)["error"]["code"],
            ErrorCode.ADMIN_SANCTION_PROHIBITED,
        )

    def test_suspend_endpoint_refuses_other_admin(self) -> None:
        resp = cast(
            HttpResponse,
            self.api.post(
                f"/api/v1/admin/users/{self.other_admin.id}/suspend/",
                {"reason": REASON},
                format="json",
            ),
        )
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(
            json.loads(resp.content)["error"]["code"],
            ErrorCode.ADMIN_SANCTION_PROHIBITED,
        )

    def test_admin_list_and_detail_expose_staff_flags(self) -> None:
        list_resp = cast(HttpResponse, self.api.get("/api/v1/admin/users/"))
        self.assertEqual(list_resp.status_code, 200)
        rows = {
            row["id"]: row for row in json.loads(list_resp.content)["data"]["results"]
        }
        self.assertTrue(rows[str(self.admin.id)]["is_staff"])
        self.assertTrue(rows[str(self.admin.id)]["is_superuser"])
        self.assertEqual(rows[str(self.admin.id)]["role"], "admin")
        self.assertFalse(rows[str(self.user.id)]["is_staff"])
        self.assertFalse(rows[str(self.user.id)]["is_superuser"])

        detail_resp = cast(
            HttpResponse,
            self.api.get(f"/api/v1/admin/users/{self.admin.id}/moderation/"),
        )
        self.assertEqual(detail_resp.status_code, 200)
        user_data = json.loads(detail_resp.content)["data"]["user"]
        self.assertTrue(user_data["is_staff"])
        self.assertTrue(user_data["is_superuser"])
        self.assertEqual(user_data["role"], "admin")
