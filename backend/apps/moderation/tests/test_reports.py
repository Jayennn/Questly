"""Reports, and the Admin decisions that resolve them.

Two properties are tested that a happy path would miss:

1. A report cannot name something the reporter could not already see, or the form
   becomes an existence oracle.
2. A decision resolves a report only when the decision names it, and only when it
   is about the same object — anything looser lets one Admin close another
   Admin's report by acting on something else.
"""

import uuid

from django.test import TestCase

from apps.audit.models import AuditAction, AuditLog
from apps.moderation.models import (
    ModerationAction,
    Report,
    ReportStatus,
    ReportTargetType,
)
from apps.moderation.services import (
    create_report,
    forward,
    list_reports,
    read_report,
    reject_report,
    resolve_for_decision,
    status_counts,
)
from apps.quests.enums import QuestStatus
from apps.quests.models import QuestApplication
from apps.quests.tests.helpers import make_quest, make_user
from apps.users.enums import Role
from config.errors import ErrorCode, ServiceError

REASON = "Asked me to move the payment off the platform."


def make_admin():
    admin = make_user()
    admin.role = Role.ADMIN
    admin.save(update_fields=["role"])
    return admin


class CreateReportTests(TestCase):
    def setUp(self) -> None:
        self.reporter = make_user()
        self.giver = make_user()

    def report_quest(self, quest, **overrides):
        body = {
            "target_type": "quest",
            "target_id": str(quest.id),
            "category": "fraud",
            "reason": REASON,
        }
        body.update(overrides)
        return create_report(self.reporter, body)

    def test_an_open_quest_can_be_reported(self) -> None:
        quest = make_quest(self.giver)

        report = self.report_quest(quest)

        self.assertEqual(report.status, ReportStatus.OPEN)
        self.assertEqual(report.target_id, quest.id)
        self.assertEqual(report.reporter, self.reporter)

    def test_a_quest_the_reporter_cannot_see_is_not_found(self) -> None:
        # The quest is `applied` and the reporter is a stranger, so it has left
        # the Guild and is invisible to them.
        quest = make_quest(self.giver, status=QuestStatus.APPLIED)

        with self.assertRaises(ServiceError) as caught:
            self.report_quest(quest)

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.REPORT_TARGET_NOT_FOUND)

    def test_the_owner_can_report_their_own_quest(self) -> None:
        quest = make_quest(self.giver, status=QuestStatus.APPLIED)
        report = create_report(
            self.giver,
            {
                "target_type": "quest",
                "target_id": str(quest.id),
                "category": "other",
                "reason": "Testing the owner path.",
            },
        )

        self.assertEqual(report.target_id, quest.id)

    def test_an_applicant_can_report_the_quest_they_applied_to(self) -> None:
        quest = make_quest(self.giver, status=QuestStatus.APPLIED)
        QuestApplication.objects.create(quest=quest, adventurer=self.reporter)

        report = self.report_quest(quest)

        self.assertEqual(report.target_id, quest.id)

    def test_an_unknown_target_is_not_found(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            create_report(
                self.reporter,
                {
                    "target_type": "quest",
                    "target_id": str(uuid.uuid4()),
                    "category": "fraud",
                    "reason": REASON,
                },
            )

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.REPORT_TARGET_NOT_FOUND)

    def test_a_message_target_is_not_found_because_chat_does_not_exist(self) -> None:
        # The enum value is accepted; there is nothing behind it. The answer is
        # the same 404 as a missing target, which is honest: there is no message.
        with self.assertRaises(ServiceError) as caught:
            create_report(
                self.reporter,
                {
                    "target_type": "message",
                    "target_id": str(uuid.uuid4()),
                    "category": "fraud",
                    "reason": REASON,
                },
            )

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.REPORT_TARGET_NOT_FOUND)

    def test_a_user_can_be_reported(self) -> None:
        target = make_user()

        report = create_report(
            self.reporter,
            {
                "target_type": "user",
                "target_id": str(target.id),
                "category": "harassment",
                "reason": REASON,
            },
        )

        self.assertEqual(report.target_type, ReportTargetType.USER)

    def test_reporting_yourself_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            create_report(
                self.reporter,
                {
                    "target_type": "user",
                    "target_id": str(self.reporter.id),
                    "category": "other",
                    "reason": REASON,
                },
            )

        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(caught.exception.code, ErrorCode.SELF_REPORT_PROHIBITED)

    def test_a_short_reason_is_refused(self) -> None:
        quest = make_quest(self.giver)

        with self.assertRaises(ServiceError) as caught:
            self.report_quest(quest, reason="bad")

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.REPORT_INVALID)

    def test_an_unknown_category_is_refused(self) -> None:
        quest = make_quest(self.giver)

        with self.assertRaises(ServiceError) as caught:
            self.report_quest(quest, category="witchcraft")

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.REPORT_INVALID)

    def test_a_duplicate_live_report_is_refused(self) -> None:
        quest = make_quest(self.giver)
        self.report_quest(quest)

        with self.assertRaises(ServiceError) as caught:
            self.report_quest(quest)

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.REPORT_ALREADY_OPEN)

    def test_a_resolved_report_does_not_block_reporting_again(self) -> None:
        quest = make_quest(self.giver)
        first = self.report_quest(quest)
        first.status = ReportStatus.REJECTED
        first.save(update_fields=["status"])

        second = self.report_quest(quest)

        self.assertNotEqual(first.id, second.id)


class ReportQueueTests(TestCase):
    def setUp(self) -> None:
        self.admin = make_admin()
        self.giver = make_user()

    def seed(self, count=2, category="fraud"):
        quest = make_quest(self.giver)
        for index in range(count):
            create_report(
                make_user(),
                {
                    "target_type": "quest",
                    "target_id": str(quest.id),
                    "category": category,
                    "reason": f"Reason number {index} for the report.",
                },
            )
        return quest

    def test_the_default_filter_is_the_untriaged_queue(self) -> None:
        self.seed()

        page = list_reports({})

        self.assertEqual(page.count, 2)
        self.assertTrue(all(r.status == ReportStatus.OPEN for r in page.results))

    def test_a_forwarded_report_is_included_by_asking_for_it(self) -> None:
        self.seed(1)
        report = Report.objects.get()
        forward(self.admin, report.id, {"destination": "quest_moderation"})

        self.assertEqual(list_reports({}).count, 0)
        self.assertEqual(list_reports({"status": "forwarded"}).count, 1)

    def test_a_comma_separated_status_list_is_accepted(self) -> None:
        self.seed(2)
        report = Report.objects.first()
        assert report is not None
        forward(self.admin, report.id, {"destination": "quest_moderation"})

        page = list_reports({"status": "open,forwarded"})

        self.assertEqual(page.count, 2)

    def test_an_unknown_status_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            list_reports({"status": "pending"})

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.INVALID_QUERY_PARAMETERS)

    def test_the_category_filter_narrows_the_queue(self) -> None:
        self.seed(1, category="fraud")
        self.seed(1, category="spam")

        self.assertEqual(list_reports({"category": "spam"}).count, 1)

    def test_the_counts_ignore_the_status_filter(self) -> None:
        # The dashboard tabs each need their own number, which is why the counts
        # are computed without the status filter the page was asked for.
        self.seed(2)
        report = Report.objects.first()
        assert report is not None
        forward(self.admin, report.id, {"destination": "quest_moderation"})

        counts = status_counts({"status": "open"})

        self.assertEqual(counts["open"], 1)
        self.assertEqual(counts["forwarded"], 1)

    def test_pagination_reports_the_pages(self) -> None:
        self.seed(3)

        page = list_reports({"page": 2, "page_size": 2})

        self.assertEqual(page.count, 3)
        self.assertEqual(len(page.results), 1)


class ForwardTests(TestCase):
    def setUp(self) -> None:
        self.admin = make_admin()
        self.report = create_report(
            make_user(),
            {
                "target_type": "quest",
                "target_id": str(make_quest(make_user()).id),
                "category": "fraud",
                "reason": REASON,
            },
        )

    def test_a_quest_report_goes_to_quest_moderation(self) -> None:
        report = forward(
            self.admin, self.report.id, {"destination": "quest_moderation"}
        )

        self.assertEqual(report.status, ReportStatus.FORWARDED)
        self.assertEqual(report.forwarded_to, "quest_moderation")
        self.assertIsNotNone(report.forwarded_at)

    def test_a_mismatched_destination_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            forward(self.admin, self.report.id, {"destination": "user_moderation"})

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(
            caught.exception.code, ErrorCode.REPORT_FORWARD_TARGET_MISMATCH
        )

    def test_a_missing_destination_is_a_validation_error(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            forward(self.admin, self.report.id, {})

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.REPORT_INVALID)

    def test_an_already_resolved_report_cannot_be_forwarded(self) -> None:
        reject_report(self.admin, self.report.id, "Nothing wrong with it at all.")

        with self.assertRaises(ServiceError) as caught:
            forward(self.admin, self.report.id, {"destination": "quest_moderation"})

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.REPORT_ALREADY_HANDLED)

    def test_the_forward_is_recorded_and_audited(self) -> None:
        forward(self.admin, self.report.id, {"destination": "quest_moderation"})

        self.assertTrue(
            ModerationAction.objects.filter(
                report=self.report, action="report_forwarded"
            ).exists()
        )
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditAction.REPORT_FORWARDED, object_id=self.report.id
            ).exists()
        )


class RejectReportTests(TestCase):
    def setUp(self) -> None:
        self.admin = make_admin()
        self.report = create_report(
            make_user(),
            {
                "target_type": "quest",
                "target_id": str(make_quest(make_user()).id),
                "category": "spam",
                "reason": REASON,
            },
        )

    def test_a_report_can_be_rejected_with_a_reason(self) -> None:
        report = reject_report(
            self.admin, self.report.id, "The quest is legitimate; no violation."
        )

        self.assertEqual(report.status, ReportStatus.REJECTED)
        self.assertEqual(report.resolution, "no_violation")
        self.assertEqual(report.resolved_by, self.admin)
        self.assertIsNotNone(report.resolved_at)

    def test_a_short_reason_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            reject_report(self.admin, self.report.id, "no")

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.code, ErrorCode.REPORT_INVALID)

    def test_a_rejected_report_cannot_be_rejected_twice(self) -> None:
        reject_report(self.admin, self.report.id, "The quest is legitimate here.")

        with self.assertRaises(ServiceError) as caught:
            reject_report(self.admin, self.report.id, "The quest is legitimate here.")

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.REPORT_ALREADY_HANDLED)

    def test_the_rejection_is_audited(self) -> None:
        reject_report(self.admin, self.report.id, "The quest is legitimate here.")

        self.assertTrue(
            AuditLog.objects.filter(action=AuditAction.REPORT_REJECTED).exists()
        )


class ResolveForDecisionTests(TestCase):
    """The R-12 rule: a decision closes a report only when it names it."""

    def setUp(self) -> None:
        self.admin = make_admin()
        self.quest = make_quest(make_user())
        self.report = create_report(
            make_user(),
            {
                "target_type": "quest",
                "target_id": str(self.quest.id),
                "category": "fraud",
                "reason": REASON,
            },
        )

    def test_a_decision_without_a_report_resolves_nothing(self) -> None:
        result = resolve_for_decision(
            self.admin,
            None,
            resolution="quest_deleted",
            target_type="quest",
            target_id=self.quest.id,
        )

        self.assertIsNone(result)
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, ReportStatus.OPEN)

    def test_a_decision_naming_the_report_resolves_it(self) -> None:
        result = resolve_for_decision(
            self.admin,
            self.report.id,
            resolution="quest_deleted",
            target_type="quest",
            target_id=self.quest.id,
        )

        self.assertIsNotNone(result)
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, ReportStatus.RESOLVED)
        self.assertEqual(self.report.resolution, "quest_deleted")

    def test_a_decision_about_a_different_object_is_refused(self) -> None:
        # Otherwise an Admin acting on quest A could close a report about quest B
        # by passing its id.
        with self.assertRaises(ServiceError) as caught:
            resolve_for_decision(
                self.admin,
                self.report.id,
                resolution="quest_deleted",
                target_type="quest",
                target_id=make_quest(make_user()).id,
            )

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.code, ErrorCode.REPORT_TARGET_MISMATCH)
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, ReportStatus.OPEN)


class ReportReadTests(TestCase):
    def test_an_unknown_report_is_not_found(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            read_report(uuid.uuid4())

        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, ErrorCode.REPORT_NOT_FOUND)

    def test_a_known_report_is_returned_with_its_reporter(self) -> None:
        reporter = make_user()
        report = create_report(
            reporter,
            {
                "target_type": "quest",
                "target_id": str(make_quest(make_user()).id),
                "category": "fraud",
                "reason": REASON,
            },
        )

        loaded = read_report(report.id)

        self.assertEqual(loaded.reporter, reporter)
