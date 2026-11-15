"""Admin moderation of quests and users: the queue, the detail, the deletion.

The deletion tests carry the most weight. The contract's R-11 correction is that
money moves because the hold is `held`, never because a quest was deleted — so an
already-refunded quest is deletable and must not refund again. A test asserts the
balance is unchanged in exactly that case.
"""

import uuid
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.audit.models import AuditAction, AuditLog
from apps.moderation.models import ModerationAction, Report
from apps.moderation.selectors import list_reported_quests, list_reported_users
from apps.moderation.services import (
    create_report,
    delete_quest,
    read_quest_for_moderation,
    read_user_for_moderation,
)
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import Quest, QuestApplication
from apps.quests.tests.helpers import fund, make_quest, make_user
from apps.users.enums import AccountStatus, Role
from apps.wallet.enums import EscrowStatus
from apps.wallet.models import EscrowHold
from apps.wallet.services import hold_for_quest
from apps.wallet.services.ledger import account_for, balance_for
from config.errors import ErrorCode, ServiceError

REASON = "Prohibited content in the description."
DELETE_REASON = "The description solicits off-platform payment."


def make_admin():
    admin = make_user()
    admin.role = Role.ADMIN
    admin.save(update_fields=["role"])
    return admin


def report_quest(reporter, quest, category="fraud"):
    return create_report(
        reporter,
        {
            "target_type": "quest",
            "target_id": str(quest.id),
            "category": category,
            "reason": "This quest asks for payment outside the platform.",
        },
    )


class ReportedQuestQueueTests(TestCase):
    def setUp(self) -> None:
        self.admin = make_admin()
        self.giver = make_user()

    def test_a_reported_quest_appears_once_with_its_report_count(self) -> None:
        quest = make_quest(self.giver)
        report_quest(make_user(), quest)
        report_quest(make_user(), quest, category="spam")

        page = list_reported_quests({})

        self.assertEqual(page["count"], 1)
        row = page["results"][0]
        self.assertEqual(row["quest"]["id"], str(quest.id))
        self.assertEqual(row["report_count"], 2)
        self.assertIsNotNone(row["latest_report"])

    def test_an_unreported_quest_does_not_appear(self) -> None:
        make_quest(self.giver)

        self.assertEqual(list_reported_quests({})["count"], 0)

    def test_the_newest_report_is_the_latest_one(self) -> None:
        quest = make_quest(self.giver)
        first = report_quest(make_user(), quest, category="spam")
        second = report_quest(make_user(), quest, category="fraud")
        # Force distinct timestamps: both were created in the same instant, and
        # the tie-break would otherwise be the id.
        Report.objects.filter(id=first.id).update(
            created_at=timezone.now() - timedelta(hours=1)
        )

        row = list_reported_quests({})["results"][0]

        self.assertEqual(row["latest_report"]["id"], str(second.id))

    def test_the_sort_orders_by_report_count_descending(self) -> None:
        busy = make_quest(self.giver, title="Busy")
        quiet = make_quest(self.giver, title="Quiet")
        for _ in range(3):
            report_quest(make_user(), busy)
        report_quest(make_user(), quiet)

        page = list_reported_quests({"sort": "-report_count"})

        self.assertEqual(page["results"][0]["quest"]["id"], str(busy.id))
        self.assertEqual(page["results"][1]["quest"]["id"], str(quiet.id))

    def test_an_unknown_sort_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            list_reported_quests({"sort": "alphabetically"})

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.INVALID_QUERY_PARAMETERS)

    def test_an_unknown_status_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            list_reported_quests({"status": "pending"})

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.INVALID_QUERY_PARAMETERS)

    def test_a_deleted_quest_leaves_the_queue(self) -> None:
        quest = make_quest(self.giver)
        report_quest(make_user(), quest)
        delete_quest(self.admin, quest.id, {"reason": DELETE_REASON})

        self.assertEqual(list_reported_quests({})["count"], 0)


class QuestModerationReadTests(TestCase):
    def setUp(self) -> None:
        self.admin = make_admin()
        self.giver = make_user()

    def test_the_admin_sees_a_fuzzy_location_never_a_precise_one(self) -> None:
        quest = make_quest(self.giver)

        data = read_quest_for_moderation(quest.id)

        self.assertEqual(data["location"]["precision"], "fuzzy")
        self.assertNotIn("point", data["location"])
        self.assertIn("location_precision_note", data)

    def test_an_open_quest_is_deletable_with_a_full_refund(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver)
        hold_for_quest(self.giver, quest)

        data = read_quest_for_moderation(quest.id)

        self.assertTrue(data["deletable"])
        self.assertEqual(data["deletion_effect"], "full_refund")
        self.assertEqual(data["escrow"]["status"], "held")

    def test_a_cancelled_quest_is_deletable_and_moves_no_money(self) -> None:
        # R-11: the allowlist includes `cancelled`, and the hold is already
        # refunded, so deleting must not refund again.
        fund(self.giver)
        quest = make_quest(self.giver, status=QuestStatus.CANCELLED)
        hold = hold_for_quest(self.giver, quest)
        hold.status = EscrowStatus.REFUNDED
        hold.save(update_fields=["status"])

        data = read_quest_for_moderation(quest.id)

        self.assertTrue(data["deletable"])
        self.assertEqual(data["deletion_effect"], "no_escrow_movement")

    def test_a_paid_quest_is_not_deletable(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver, status=QuestStatus.PAID)
        hold_for_quest(self.giver, quest)

        data = read_quest_for_moderation(quest.id)

        self.assertFalse(data["deletable"])
        self.assertEqual(data["deletion_effect"], "refused")

    def test_an_in_progress_quest_is_not_deletable(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver, status=QuestStatus.IN_PROGRESS)
        hold_for_quest(self.giver, quest)

        self.assertFalse(read_quest_for_moderation(quest.id)["deletable"])

    def test_the_adventurer_is_reported_when_there_is_one(self) -> None:
        fund(self.giver)
        adventurer = make_user()
        quest = make_quest(self.giver, status=QuestStatus.ACCEPTED)
        hold_for_quest(self.giver, quest)
        QuestApplication.objects.create(
            quest=quest,
            adventurer=adventurer,
            status=ApplicationStatus.ACCEPTED,
            decided_at=timezone.now(),
        )

        data = read_quest_for_moderation(quest.id)

        self.assertEqual(data["adventurer"]["id"], str(adventurer.id))

    def test_the_reports_on_the_quest_are_listed(self) -> None:
        quest = make_quest(self.giver)
        report_quest(make_user(), quest)

        data = read_quest_for_moderation(quest.id)

        self.assertEqual(len(data["reports"]), 1)

    def test_an_unknown_quest_is_not_found(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            read_quest_for_moderation(uuid.uuid4())

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.QUEST_NOT_FOUND)


class DeleteQuestTests(TestCase):
    def setUp(self) -> None:
        self.admin = make_admin()
        self.giver = make_user()

    def test_an_open_quest_is_soft_deleted_and_refunded(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver)
        hold_for_quest(self.giver, quest)
        before = balance_for(account_for(self.giver)).available

        result = delete_quest(self.admin, quest.id, {"reason": DELETE_REASON})

        quest.refresh_from_db()
        self.assertTrue(result["quest"]["deleted"])
        self.assertIsNotNone(quest.deleted_at)
        self.assertEqual(quest.deleted_by, self.admin)
        self.assertEqual(result["escrow"]["status"], "refunded")
        self.assertEqual(result["refunded_to"]["amount"], "50000.00")
        self.assertEqual(
            balance_for(account_for(self.giver)).available, before + 50_000
        )

    def test_the_row_is_retained_so_the_ledger_does_not_dangle(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver)
        hold_for_quest(self.giver, quest)

        delete_quest(self.admin, quest.id, {"reason": DELETE_REASON})

        self.assertIsNotNone(Quest.all_objects.filter(id=quest.id).first())
        self.assertEqual(EscrowHold.objects.filter(quest=quest).count(), 1)

    def test_a_deleted_quest_disappears_from_every_read(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver)
        hold_for_quest(self.giver, quest)

        delete_quest(self.admin, quest.id, {"reason": DELETE_REASON})

        self.assertIsNone(Quest.objects.filter(id=quest.id).first())

    def test_an_already_refunded_quest_moves_no_money(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver, status=QuestStatus.EXPIRED)
        hold = hold_for_quest(self.giver, quest)
        hold.status = EscrowStatus.REFUNDED
        hold.save(update_fields=["status"])
        before = balance_for(account_for(self.giver)).available

        result = delete_quest(self.admin, quest.id, {"reason": DELETE_REASON})

        self.assertEqual(result["escrow"]["status"], "refunded")
        self.assertIsNone(result["refunded_to"])
        self.assertEqual(balance_for(account_for(self.giver)).available, before)

    def test_a_paid_quest_is_refused_and_the_refusal_is_audited(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver, status=QuestStatus.PAID)
        hold_for_quest(self.giver, quest)

        with self.assertRaises(ServiceError) as caught:
            delete_quest(self.admin, quest.id, {"reason": DELETE_REASON})

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.QUEST_NOT_DELETABLE)
        quest.refresh_from_db()
        self.assertIsNone(quest.deleted_at)
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditAction.QUEST_DELETE_REFUSED, object_id=quest.id
            ).exists()
        )

    def test_a_repeat_call_replays_without_a_second_refund(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver)
        hold_for_quest(self.giver, quest)
        first = delete_quest(self.admin, quest.id, {"reason": DELETE_REASON})
        after_first = balance_for(account_for(self.giver)).available

        second = delete_quest(self.admin, quest.id, {"reason": DELETE_REASON})

        self.assertFalse(first["idempotent_replay"])
        self.assertTrue(second["idempotent_replay"])
        self.assertEqual(second["quest"]["deleted_at"], first["quest"]["deleted_at"])
        self.assertEqual(balance_for(account_for(self.giver)).available, after_first)

    def test_pending_applications_are_closed(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver, status=QuestStatus.APPLIED)
        hold_for_quest(self.giver, quest)
        application = QuestApplication.objects.create(
            quest=quest, adventurer=make_user()
        )

        delete_quest(self.admin, quest.id, {"reason": DELETE_REASON})

        application.refresh_from_db()
        self.assertEqual(application.status, ApplicationStatus.CANCELLED_BY_ADMIN)

    def test_the_deletion_is_recorded_as_a_moderation_action(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver)
        hold_for_quest(self.giver, quest)

        delete_quest(self.admin, quest.id, {"reason": DELETE_REASON})

        self.assertTrue(
            ModerationAction.objects.filter(
                action="quest_deleted", target_id=quest.id
            ).exists()
        )

    def test_a_named_report_is_resolved(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver)
        hold_for_quest(self.giver, quest)
        report = report_quest(make_user(), quest)

        result = delete_quest(
            self.admin,
            quest.id,
            {"reason": DELETE_REASON, "report_id": str(report.id)},
        )

        report.refresh_from_db()
        self.assertEqual(report.status, "resolved")
        self.assertEqual(report.resolution, "quest_deleted")
        self.assertEqual(result["report"]["resolution"], "quest_deleted")

    def test_a_report_about_another_quest_is_refused(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver)
        hold_for_quest(self.giver, quest)
        other = make_quest(self.giver, title="Different quest")
        report = report_quest(make_user(), other)

        with self.assertRaises(ServiceError) as caught:
            delete_quest(
                self.admin,
                quest.id,
                {"reason": DELETE_REASON, "report_id": str(report.id)},
            )

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.REPORT_TARGET_MISMATCH)
        quest.refresh_from_db()
        self.assertIsNone(quest.deleted_at)

    def test_a_short_reason_is_refused(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver)
        hold_for_quest(self.giver, quest)

        with self.assertRaises(ServiceError) as caught:
            delete_quest(self.admin, quest.id, {"reason": "bad"})

        self.assertEqual(caught.exception.status_code, 400)
        # A malformed deletion reason is a bad field, not a bad report: the
        # report this deletion may cite is a separate, optional value.
        self.assertEqual(caught.exception.code, ErrorCode.VALIDATION_ERROR)

    def test_an_unknown_quest_is_not_found(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            delete_quest(self.admin, uuid.uuid4(), {"reason": DELETE_REASON})

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.QUEST_NOT_FOUND)


class ReportedUserQueueTests(TestCase):
    def setUp(self) -> None:
        self.admin = make_admin()

    def report_user(self, reporter, target, category="harassment"):
        return create_report(
            reporter,
            {
                "target_type": "user",
                "target_id": str(target.id),
                "category": category,
                "reason": "Sent abusive messages after the quest ended.",
            },
        )

    def test_a_reported_user_appears_with_a_count(self) -> None:
        target = make_user()
        self.report_user(make_user(), target)
        self.report_user(make_user(), target, category="spam")

        page = list_reported_users({})

        self.assertEqual(page["count"], 1)
        self.assertEqual(page["results"][0]["user"]["id"], str(target.id))
        self.assertEqual(page["results"][0]["report_count"], 2)

    def test_the_account_status_filter_narrows_the_list(self) -> None:
        active = make_user()
        suspended = make_user()
        suspended.account_status = AccountStatus.SUSPENDED
        suspended.save(update_fields=["account_status"])
        self.report_user(make_user(), active)
        self.report_user(make_user(), suspended)

        page = list_reported_users({"account_status": "suspended"})

        self.assertEqual(page["count"], 1)
        self.assertEqual(page["results"][0]["user"]["id"], str(suspended.id))

    def test_an_unknown_account_status_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            list_reported_users({"account_status": "ghosted"})

        self.assertEqual(caught.exception.status_code, 400)
        # A filter value in a listing is a query-parameter problem, not a bad
        # report: the same helper validates a report body and a filter, and only
        # the caller knows which condition it is describing.
        self.assertEqual(caught.exception.code, ErrorCode.INVALID_QUERY_PARAMETERS)


class UserModerationReadTests(TestCase):
    def setUp(self) -> None:
        self.admin = make_admin()

    def test_the_identity_and_the_derived_totals_are_present(self) -> None:
        user = make_user()

        data = read_user_for_moderation(user.id)

        self.assertEqual(data["user"]["id"], str(user.id))
        self.assertEqual(data["user"]["email"], user.email)
        self.assertEqual(data["wallet"]["available_balance"], "0.00")
        self.assertEqual(data["gamification"]["level"], 1)

    def test_the_completion_rate_is_the_computed_one(self) -> None:
        # Not a placeholder: an Admin judging a report needs the number the
        # product shows, which is the one derived from stored events.
        user = make_user()

        data = read_user_for_moderation(user.id)

        self.assertEqual(data["gamification"]["completion_rate"], "0.00")

    def test_reports_and_actions_are_listed(self) -> None:
        target = make_user()
        create_report(
            make_user(),
            {
                "target_type": "user",
                "target_id": str(target.id),
                "category": "fraud",
                "reason": "Asked for my bank details in a chat.",
            },
        )
        ModerationAction.objects.create(
            admin=self.admin,
            action="user_suspended",
            target_type="user",
            target_id=target.id,
            reason="Confirmed.",
        )

        data = read_user_for_moderation(target.id)

        self.assertEqual(len(data["reports"]), 1)
        self.assertEqual(len(data["activity"]["moderation_actions"]), 1)

    def test_recent_quests_are_listed(self) -> None:
        user = make_user()
        make_quest(user, title="Recent one")

        data = read_user_for_moderation(user.id)

        self.assertEqual(len(data["recent_quests"]), 1)
        self.assertEqual(data["activity"]["quests_created"], 1)

    def test_an_unknown_user_is_not_found(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            read_user_for_moderation(uuid.uuid4())

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.USER_NOT_FOUND)


class SoftDeleteVisibilityTests(TestCase):
    """A soft delete is only real if every read honours it."""

    def setUp(self) -> None:
        self.admin = make_admin()
        self.giver = make_user()

    def test_a_deleted_quest_is_hidden_from_the_guild(self) -> None:
        from apps.quests.selectors import browse_quests

        quest = make_quest(self.giver)
        delete_quest(self.admin, quest.id, {"reason": DELETE_REASON})

        # `browse_quests` takes the raw params and parses them itself.
        page = browse_quests(
            make_user(), {"latitude": "-7.771234", "longitude": "110.377890"}
        )

        self.assertEqual([row.id for row in page.quests if row.id == quest.id], [])

    def test_a_deleted_quest_is_hidden_from_the_owners_list(self) -> None:
        from apps.quests.selectors import browse_quests

        quest = make_quest(self.giver)
        delete_quest(self.admin, quest.id, {"reason": DELETE_REASON})

        page = browse_quests(self.giver, {"scope": "mine"})

        self.assertEqual([row.id for row in page.quests], [])

    def test_a_deleted_quest_cannot_be_applied_to(self) -> None:
        from apps.quests.services import apply_to_quest

        quest = make_quest(self.giver)
        delete_quest(self.admin, quest.id, {"reason": DELETE_REASON})

        with self.assertRaises(ServiceError) as caught:
            apply_to_quest(make_user(), quest.id)

        self.assertEqual(caught.exception.status_code, 404)

    def test_the_moderation_read_still_finds_it(self) -> None:
        # The report outlives the quest, so an Admin must be able to open the
        # quest that was deleted and see why.
        quest = make_quest(self.giver)
        delete_quest(self.admin, quest.id, {"reason": DELETE_REASON})

        data = read_quest_for_moderation(quest.id)

        self.assertIsNotNone(data["quest"]["deleted_at"])

    def test_it_is_not_reportable_after_deletion(self) -> None:
        quest = make_quest(self.giver)
        delete_quest(self.admin, quest.id, {"reason": DELETE_REASON})

        with self.assertRaises(ServiceError) as caught:
            create_report(
                make_user(),
                {
                    "target_type": "quest",
                    "target_id": str(quest.id),
                    "category": "fraud",
                    "reason": "This quest asks for payment outside the platform.",
                },
            )

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.REPORT_TARGET_NOT_FOUND)
